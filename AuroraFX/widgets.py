"""Small hand-drawn widgets that give AuroraFX its dark, glassy look."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Sequence

import theme


def label(parent, text: str = "", *, size: int = 10, bold: bool = False,
          fg: str = theme.TEXT, bg: str = theme.PANEL, **kwargs) -> tk.Label:
    return tk.Label(parent, text=text, font=theme.font(size, bold), fg=fg, bg=bg, **kwargs)


def button(parent, text: str, command: Callable[[], None] | None = None, *,
           primary: bool = False, danger: bool = False,
           small: bool = False) -> tk.Button:
    fill = theme.ACCENT if primary else theme.PANEL_2
    hover = theme.ACCENT_HOVER if primary else theme.PANEL_3
    fg = "#141018" if primary else (theme.RED if danger else theme.TEXT)
    widget = tk.Button(parent, text=text, command=command,
                       font=theme.font(9 if small else 10, True), relief="flat", bd=0,
                       highlightthickness=0, padx=10 if small else 15,
                       pady=3 if small else 6, cursor="hand2", bg=fill, fg=fg,
                       activebackground=hover, activeforeground=fg)
    widget.bind("<Enter>", lambda _e: widget.configure(bg=hover))
    widget.bind("<Leave>", lambda _e: widget.configure(bg=fill))
    return widget


class Card(tk.Frame):
    """Dark panel with a hairline border and an inner padded body."""

    def __init__(self, master, *, padding: int = 18, bg: str = theme.PANEL, **kwargs):
        super().__init__(master, bg=bg, highlightbackground=theme.BORDER,
                         highlightthickness=1, **kwargs)
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


class Slider(tk.Canvas):
    """Flat white slider with an optional tick-label row, drawn on a canvas."""

    def __init__(self, master, *, minimum: float = 0.0, maximum: float = 100.0,
                 value: float | None = None, step: float = 1.0,
                 command: Callable[[float], None] | None = None,
                 ticks: Sequence[tuple[float, str]] = (),
                 bg: str = theme.PANEL, track: str = theme.TRACK,
                 fill: str = theme.WHITE, knob: str = theme.WHITE, pad: int = 12):
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = float(step) if step else 0.0
        self._value = self._clamp(float(value if value is not None else self._min))
        self._command = command
        self._ticks = list(ticks)
        self._track = track
        self._fill = fill
        self._knob = knob
        self._pad = pad
        self._bg = bg
        height = 54 if self._ticks else 36
        super().__init__(master, bg=bg, height=height, highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=True)
        self._track_y = 12 if self._ticks else height // 2
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<Left>", lambda _e: self._nudge(-1))
        self.bind("<Right>", lambda _e: self._nudge(1))
        self.bind("<Home>", lambda _e: self._set(self._min, notify=True))
        self.bind("<End>", lambda _e: self._set(self._max, notify=True))
        self.after_idle(self._redraw)

    # -- public API ---------------------------------------------------------
    def get(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._set(value, notify=False)

    # -- internals ----------------------------------------------------------
    def _clamp(self, value: float) -> float:
        return max(self._min, min(self._max, value))

    def _snap(self, value: float) -> float:
        value = self._clamp(value)
        if self._step:
            value = self._min + round((value - self._min) / self._step) * self._step
            value = round(value, 6)
        return self._clamp(value)

    def _set(self, value: float, *, notify: bool) -> None:
        value = self._snap(value)
        if value == self._value:
            return
        self._value = value
        self._redraw()
        if notify and self._command:
            self._command(value)

    def _from_x(self, x: float) -> None:
        width = self.winfo_width()
        x0, x1 = self._pad, width - self._pad
        if x1 <= x0:
            return
        frac = (x - x0) / (x1 - x0)
        self._set(self._min + frac * (self._max - self._min), notify=True)

    def _on_press(self, event):
        self.focus_set()
        self._from_x(event.x)

    def _on_drag(self, event):
        self._from_x(event.x)

    def _nudge(self, direction: int):
        step = self._step or (self._max - self._min) / 100
        self._set(self._value + direction * step, notify=True)

    def _frac(self, value: float) -> float:
        span = self._max - self._min
        return 0.0 if span <= 0 else (value - self._min) / span

    def _redraw(self):
        self.delete("all")
        width = self.winfo_width()
        if width <= 1:
            return
        x0, x1 = self._pad, width - self._pad
        y = self._track_y
        x = x0 + self._frac(self._value) * (x1 - x0)
        self.create_line(x0, y, x1, y, fill=self._track, width=4, capstyle="round")
        if x - x0 > 0.5:
            self.create_line(x0, y, x, y, fill=self._fill, width=4, capstyle="round")
        self.create_oval(x - 8, y - 8, x + 8, y + 8, fill=self._knob,
                         outline=self._bg, width=3)
        for tick_value, text in self._ticks:
            frac = max(0.0, min(1.0, self._frac(tick_value)))
            tx = x0 + frac * (x1 - x0)
            anchor = "nw" if frac <= 0.01 else "ne" if frac >= 0.99 else "n"
            self.create_text(tx, y + 15, text=text, anchor=anchor,
                             fill=theme.DIM, font=theme.font(8))


class CheckBox(tk.Canvas):
    def __init__(self, master, *, checked: bool = True,
                 command: Callable[[bool], None] | None = None,
                 bg: str = theme.PANEL_2, size: int = 24):
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._checked = checked
        self._command = command
        self._size = size
        self.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<Enter>", lambda _e: self._draw(hover=True))
        self.bind("<Leave>", lambda _e: self._draw())
        self._draw()

    @property
    def checked(self) -> bool:
        return self._checked

    def set(self, checked: bool) -> None:
        self._checked = bool(checked)
        self._draw()

    def toggle(self) -> None:
        self._checked = not self._checked
        self._draw()
        if self._command:
            self._command(self._checked)

    def _draw(self, hover: bool = False) -> None:
        self.delete("all")
        s = self._size
        outline = theme.WHITE if (hover or self._checked) else "#7c7c88"
        self.create_rectangle(3, 3, s - 3, s - 3, outline=outline, width=2)
        if self._checked:
            self.create_line(7, s * 0.52, s * 0.42, s * 0.72, s - 7, s * 0.28,
                             fill=theme.WHITE, width=2, capstyle="round",
                             joinstyle="round")


class Toggle(tk.Canvas):
    WIDTH = 46
    HEIGHT = 26

    def __init__(self, master, *, value: bool = False,
                 command: Callable[[bool], None] | None = None,
                 bg: str = theme.PANEL, accent: str = theme.ACCENT):
        super().__init__(master, width=self.WIDTH, height=self.HEIGHT, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._value = value
        self._command = command
        self._accent = accent
        self.bind("<Button-1>", lambda _e: self.toggle())
        self._draw()

    @property
    def value(self) -> bool:
        return self._value

    def set(self, value: bool) -> None:
        self._value = bool(value)
        self._draw()

    def toggle(self) -> None:
        self._value = not self._value
        self._draw()
        if self._command:
            self._command(self._value)

    def _draw(self) -> None:
        self.delete("all")
        colour = self._accent if self._value else theme.TRACK
        self.create_oval(2, 3, 22, 23, fill=colour, outline=colour)
        self.create_oval(24, 3, 44, 23, fill=colour, outline=colour)
        self.create_rectangle(12, 3, 34, 23, fill=colour, outline=colour)
        cx = 33 if self._value else 13
        self.create_oval(cx - 8, 5, cx + 8, 21, fill=theme.WHITE, outline="")


class StatusPill(tk.Frame):
    def __init__(self, master, text: str = "", bg: str = theme.BG):
        super().__init__(master, bg=bg)
        self._bg = bg
        self.dot = tk.Canvas(self, width=10, height=10, bg=bg, highlightthickness=0)
        self.dot.pack(side="left", padx=(0, 6))
        self.label = tk.Label(self, text=text, font=theme.font(9),
                              fg=theme.MUTED, bg=bg)
        self.label.pack(side="left")
        self._ok = True
        self._draw_dot()

    def _draw_dot(self) -> None:
        self.dot.delete("all")
        colour = theme.GREEN if self._ok else theme.AMBER
        self.dot.create_oval(2, 2, 9, 9, fill=colour, outline="")

    def set(self, text: str, ok: bool = True) -> None:
        self.label.configure(text=text)
        self._ok = ok
        self._draw_dot()


class NavItem(tk.Frame):
    def __init__(self, master, glyph: str, text: str, command: Callable[[], None]):
        super().__init__(master, bg=theme.SIDEBAR, cursor="hand2")
        self._command = command
        self._active = False
        self._bar = tk.Frame(self, width=3, bg=theme.SIDEBAR)
        self._bar.pack(side="left", fill="y")
        self._icon = tk.Label(self, text=glyph, font=theme.font(11),
                              fg=theme.MUTED, bg=theme.SIDEBAR, width=3)
        self._icon.pack(side="left", padx=(10, 0), pady=7)
        self._label = tk.Label(self, text=text, font=theme.font(10),
                               fg=theme.MUTED, bg=theme.SIDEBAR)
        self._label.pack(side="left", padx=(4, 12))
        for widget in (self, self._bar, self._icon, self._label):
            widget.bind("<Button-1>", lambda _e: self._command())
            widget.bind("<Enter>", self._hover_on)
            widget.bind("<Leave>", self._hover_off)

    def _paint(self, bg: str, fg: str, bar: str) -> None:
        for widget in (self, self._bar, self._icon, self._label):
            widget.configure(bg=bg)
        self._bar.configure(bg=bar)
        self._icon.configure(fg=fg)
        self._label.configure(fg=fg)

    def set_active(self, active: bool) -> None:
        self._active = active
        if active:
            self._paint(theme.PANEL, theme.TEXT, theme.ACCENT)
        else:
            self._paint(theme.SIDEBAR, theme.MUTED, theme.SIDEBAR)

    def _hover_on(self, _event=None) -> None:
        if not self._active:
            self._paint("#17171c", theme.TEXT, "#17171c")

    def _hover_off(self, _event=None) -> None:
        if not self._active:
            self.set_active(False)


class ScrollFrame(tk.Frame):
    """Canvas-backed scrolling area; access the content frame via .body."""

    def __init__(self, master, *, bg: str = theme.BG):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                     bg=theme.PANEL_2, troughcolor=bg,
                                     activebackground=theme.PANEL_3, width=10,
                                     relief="flat", bd=0, highlightthickness=0,
                                     elementborderwidth=0)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", padx=(8, 0))
        self.body.bind("<Configure>",
                       lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self._window, width=e.width))
