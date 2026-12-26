---
title: "Quota 4x Next Day workflow, WinRT OCR comma-spacing, and click-through HUD overlay"
author: Fanul
date: 2026-12-26
branch: main
id: l-8040a9da
scope: repo
status: active
src: agent
touches:
  - src/fishinc_bot/application/fishing_cycle.py
---

After 4 fishing cycles (configurable day_quota) or when Summary is visible via OCR, FishingCycleRunner waits summary_delay then clicks Next Day (priority: OCR bounding box -> F7 pinned relative pos -> 50%/78% fallback) and resets daily quota. WinRT OcrEngine inserts spaces around commas (e.g. '\ ,250'), so MONEY_RE allows optional whitespace around separators; persistent ocr_worker.ps1 streams JSON lines without respawning PowerShell and closes stdin/stdout cleanly on shutdown. TkHudOverlay uses WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_TOPMOST|WS_EX_NOACTIVATE so clicks pass through and Focus Guard never falsely pauses.
