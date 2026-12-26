---
title: Win32 64-bit SendInput ABI and Spacebar suppression for FishingInc.exe
author: Fanul
date: 2026-12-26
id: l-0a381429
scope: repo
status: active
src: agent
---

FishingInc.exe is a Unity game that also binds Spacebar to hook/reel and reads hardware mouse state. Use Win32MouseAdapter (SendInput with 64-bit safe ctypes INPUT struct, sizeof == 40) with guaranteed force_release() on stop or focus loss, and Win32HotkeyListener (WH_KEYBOARD_LL) to consume Space only when FishingInc/CMD is focused or the bot is active so Space never leaks into the game or breaks typing in other apps.
