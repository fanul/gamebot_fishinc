"""Presentation layer exports."""

from fishinc_bot.presentation.cli import build_parser, main
from fishinc_bot.presentation.dashboard import AnsiDashboardRenderer

__all__ = ["AnsiDashboardRenderer", "build_parser", "main"]
