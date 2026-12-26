---
title: "Hexagonal enterprise architecture, LOC discipline, Trail-Code, and git push workflow"
author: Fanul
date: 2026-12-26
id: l-604efbb3
scope: repo
status: active
src: agent
---

Always keep this repository structured in 4 Hexagonal layers (domain, application, infrastructure, presentation) with focused single-responsibility modules (~50-220 LOC per file). domain/ must stay free of OS/UI dependencies and application/ must communicate only through domain/ports.py protocols. Always update the Trail-Code graph (trail build) and commit + push to GitHub after completing coding tasks.
