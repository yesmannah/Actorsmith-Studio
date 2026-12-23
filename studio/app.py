"""Starts the Actorsmith Studio window.

Studio needs only PySide6 (it runs on One Click Retarget's .venv). The four programs run as their own processes
with their own Python, and their windows are shown inside Studio (embed.py).
"""
from __future__ import annotations


def main() -> int:
    from .window import run_window
    return run_window()
