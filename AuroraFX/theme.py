"""Colour palette, fonts and tiny drawing helpers shared by the UI."""
from __future__ import annotations

import tkinter as tk

# Base surfaces
BG = "#0f0f12"
SIDEBAR = "#131317"
PANEL = "#1a1a1f"
PANEL_2 = "#202027"
PANEL_3 = "#26262e"
BORDER = "#2c2c35"

# Text
TEXT = "#f2f2f6"
MUTED = "#9b9ba6"
DIM = "#6b6b76"

# Accents
ACCENT = "#b16cff"
ACCENT_HOVER = "#c084fc"
ACCENT_2 = "#ff5ea8"
GREEN = "#4ade80"
AMBER = "#fbbf24"
RED = "#f87171"
WHITE = "#ffffff"

TRACK = "#3a3a44"

FONT = "Segoe UI"


def font(size: int = 10, bold: bool = False) -> tuple:
    return (FONT, size, "bold") if bold else (FONT, size)


def _mix(c1: str, c2: str, t: float) -> str:
    a = tuple(int(c1[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(c2[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def draw_gradient(canvas: tk.Canvas, width: int, height: int, start: str, end: str,
                  segments: int = 160) -> None:
    """Paint a horizontal gradient onto a canvas."""
    canvas.delete("all")
    if width <= 1:
        return
    seg_w = width / segments
    for i in range(segments):
        t = i / max(1, segments - 1)
        canvas.create_rectangle(i * seg_w, 0, (i + 1) * seg_w + 1, height,
                                fill=_mix(start, end, t), outline="")
