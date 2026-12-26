---
title: "6-step adaptive Vision + Fast ROI OCR engine for variable bite, variable reel, and verified Next Day"
author: Fanul
date: 2026-12-26
branch: main
id: l-25a82b4f
scope: repo
status: active
src: agent
touches:
  - src/fishinc_bot/application/fishing_cycle.py
---

Fishing Inc has variable bite times and variable fish reel durations (small fish finish fast, heavy fish take longer). AdaptiveSensorSuite combines ~28Hz in-memory GDI32+numpy bobber splash detection with ~30-50ms downscaled ROI WinRT OCR (max_width=960) to detect bites dynamically, release reel immediately on OCR catch/quota/Summary or idle-pond thumbnail match (bounded by hold_min_duration..hold_max_duration), and verify Summary dismissal via SummaryTransitionHandler with up to 2 retries.
