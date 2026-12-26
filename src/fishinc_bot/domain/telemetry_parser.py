"""Pure Fast-OCR text & spatial layout parser for Fishing Inc state & telemetry."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Optional

from fishinc_bot.domain.enums import ScreenState
from fishinc_bot.domain.models import OcrLine, Point, WindowRect

MONEY_RE = re.compile(r"\$\s*(\d+(?:\s*,\s*\d{3})*(?:\s*\.\s*\d+)?|\d+(?:\.\d+)?)\s*([KMBkmb])?")
REWARD_RE = re.compile(r"\+\s*\$\s*\d+")
QUOTA_RE = re.compile(r"\b(\d{1,2})\s*[/|\\]\s*(\d{1,2})\b")
CASTS_LEFT_RE = re.compile(r"\b(\d{1,2})\s*(?:casts?\s*left|left|remaining)\b", re.IGNORECASE)
DAY_RE = re.compile(r"\bday\s*#?\s*(\d{1,4})\b", re.IGNORECASE)
WEIGHT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:kg|lb|lbs|cm|in)\b", re.IGNORECASE)
MAX_REEL_RE = re.compile(r"\bmax\s*reel\b", re.IGNORECASE)

BITE_KEYWORDS = ("bite", "hook!", "click!", "strike", "pull!", "nibbl")
REEL_KEYWORDS = ("hold to reel", "reeling", "tension", "keep holding", "reel in")
SUMMARY_KEYWORDS = ("summary", "day complete", "daily summary", "day ended", "day report")
NEXT_DAY_KEYWORDS = ("next day", "start next day")

RARITY_KEYWORDS = (
    ("legendary", "LEGENDARY!"),
    ("mythic", "MYTHIC!"),
    ("epic", "EPIC!"),
    ("rare", "RARE!"),
    ("uncommon", "UNCOMMON"),
    ("common", "COMMON"),
)


@dataclass(frozen=True)
class ParsedScreenTelemetry:
    """Structured facts & inferred game state extracted from one Fast OCR frame."""

    money_text: Optional[str] = None
    money_value: Optional[float] = None
    quota_done: Optional[int] = None
    quota_total: Optional[int] = None
    casts_remaining: Optional[int] = None
    day_number: Optional[int] = None
    summary_visible: bool = False
    next_day_rel_pos: Optional[Point] = None
    bite_prompt_detected: bool = False
    reeling_detected: bool = False
    catch_detected: bool = False
    catch_note: Optional[str] = None
    max_reel_detected: bool = False
    screen_state: ScreenState = ScreenState.UNKNOWN


def parse_money_amount(raw_number: str, suffix: Optional[str]) -> Optional[float]:
    try:
        value = float(raw_number.replace(",", "").replace(" ", ""))
    except ValueError:
        return None
    if not suffix:
        return value
    mult = {"k": 1_000.0, "m": 1_000_000.0, "b": 1_000_000_000.0}.get(suffix.lower(), 1.0)
    return value * mult


def format_currency(value: float) -> str:
    sign = "+" if value > 0 else ("-" if value < 0 else "")
    mag = abs(value)
    if mag >= 1_000_000:
        return f"{sign}${mag / 1_000_000:.2f}M"
    if mag >= 1_000:
        return f"{sign}${mag:,.0f}"
    if mag == int(mag):
        return f"{sign}${int(mag)}"
    return f"{sign}${mag:.2f}"


def parse_ocr_lines(lines: list[OcrLine], window_rect: WindowRect) -> ParsedScreenTelemetry:
    """Extract money, quota, Summary/Next Day button, bite/reel/catch cues, and ScreenState."""
    money_text: Optional[str] = None
    money_value: Optional[float] = None
    quota_done: Optional[int] = None
    quota_total: Optional[int] = None
    casts_remaining: Optional[int] = None
    day_number: Optional[int] = None
    summary_visible = False
    next_day_rel_pos: Optional[Point] = None
    bite_prompt = False
    reeling_detected = False
    catch_detected = False
    catch_note: Optional[str] = None
    max_reel_detected = False

    win_w = max(1, window_rect.width)
    center_min_x = int(win_w * 0.20)
    center_max_x = int(win_w * 0.80)

    for line in lines:
        text = line.text.strip()
        if not text:
            continue
        low = text.lower()

        if money_text is None and not REWARD_RE.search(text):
            m = MONEY_RE.search(text)
            if m:
                money_value = parse_money_amount(m.group(1), m.group(2))
                money_text = m.group(0).replace(" ", "")

        if day_number is None:
            dm = DAY_RE.search(text)
            if dm:
                day_number = int(dm.group(1))

        qm = QUOTA_RE.search(text)
        if qm:
            done_val, total_val = int(qm.group(1)), int(qm.group(2))
            if 1 <= total_val <= 25 and 0 <= done_val <= total_val:
                in_center = center_min_x <= line.center.x <= center_max_x
                if in_center or quota_total is None:
                    quota_done = done_val
                    quota_total = total_val

        clm = CASTS_LEFT_RE.search(text)
        if clm and casts_remaining is None:
            casts_remaining = int(clm.group(1))

        if any(k in low for k in NEXT_DAY_KEYWORDS) or low == "continue":
            summary_visible = True
            next_day_rel_pos = line.center
        elif any(k in low for k in SUMMARY_KEYWORDS):
            summary_visible = True

        if any(k in low for k in BITE_KEYWORDS) or text in ("!", "!!", "!!!"):
            bite_prompt = True

        if any(k in low for k in REEL_KEYWORDS):
            reeling_detected = True

        if MAX_REEL_RE.search(text):
            max_reel_detected = True

        detected = _detect_catch_note(text, low)
        if detected is not None:
            catch_detected = True
            if catch_note is None:
                catch_note = detected

    state = _infer_screen_state(
        summary_visible=summary_visible,
        catch_detected=catch_detected,
        bite_prompt=bite_prompt,
        reeling_detected=reeling_detected or max_reel_detected,
        has_hud=(money_text is not None or quota_total is not None or day_number is not None),
    )

    return ParsedScreenTelemetry(
        money_text=money_text,
        money_value=money_value,
        quota_done=quota_done,
        quota_total=quota_total,
        casts_remaining=casts_remaining,
        day_number=day_number,
        summary_visible=summary_visible,
        next_day_rel_pos=next_day_rel_pos,
        bite_prompt_detected=bite_prompt,
        reeling_detected=reeling_detected,
        catch_detected=catch_detected,
        catch_note=catch_note,
        max_reel_detected=max_reel_detected,
        screen_state=state,
    )


def _detect_catch_note(raw_text: str, low_text: str) -> Optional[str]:
    if "escaped" in low_text or "got away" in low_text or "missed" in low_text or "snapped" in low_text:
        return "LEPAS (Escaped)"
    prefix = "PERFECT! " if "perfect" in low_text else ""
    for key, label in RARITY_KEYWORDS:
        if key in low_text:
            return f"{prefix}TERTANGKAP ({label})"
    if "caught" in low_text or "new fish" in low_text or REWARD_RE.search(raw_text):
        return f"{prefix}TERTANGKAP!"
    if WEIGHT_RE.search(raw_text):
        return f"{prefix}TERTANGKAP ({raw_text.strip()})"
    if prefix:
        return "PERFECT HOOK!"
    return None


def _infer_screen_state(
    summary_visible: bool,
    catch_detected: bool,
    bite_prompt: bool,
    reeling_detected: bool,
    has_hud: bool,
) -> ScreenState:
    if summary_visible:
        return ScreenState.SUMMARY_DASHBOARD
    if catch_detected:
        return ScreenState.CATCH_POPUP
    if bite_prompt:
        return ScreenState.BITE_ALERT
    if reeling_detected:
        return ScreenState.REELING
    if has_hud:
        return ScreenState.IDLE_POND
    return ScreenState.UNKNOWN
