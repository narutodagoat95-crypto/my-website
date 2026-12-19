"""AuroraFX - in-game display tuning for Windows.

A dark desktop control panel that changes the whole screen through the display's
gamma ramp: saturation, contrast, brightness, gamma and colour temperature, with
saved profiles that can follow a game automatically.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

import gamma
import profiles
import theme
from widgets import (Card, CheckBox, NavItem, ScrollFrame, Slider, StatusPill,
                     Toggle, button, label)

APP_VERSION = "1.0.0"

DEFAULTS = {
    "saturation": 100,
    "contrast": 100,
    "brightness": 100,
    "gamma": 1.0,
    "temperature": 6500,
}

SPECS = {
    "saturation": {
        "name": "Saturation",
        "minimum": 0, "maximum": 300, "step": 1, "decimals": 0, "suffix": "%",
        "ticks": ((0, "0"), (100, "100"), (200, "200"), (300, "300")),
    },
    "contrast": {
        "name": "Contrast",
        "minimum": 0, "maximum": 200, "step": 1, "decimals": 0, "suffix": "%",
        "ticks": ((0, "0"), (100, "100"), (200, "200")),
    },
    "brightness": {
        "name": "Brightness",
        "minimum": 0, "maximum": 200, "step": 1, "decimals": 0, "suffix": "%",
        "ticks": ((0, "0"), (100, "100"), (200, "200")),
    },
    "gamma": {
        "name": "Gamma",
        "minimum": 0.5, "maximum": 2.5, "step": 0.01, "decimals": 2, "suffix": "",
        "ticks": ((0.5, "0.50"), (1.0, "1.00"), (1.5, "1.50"),
                  (2.0, "2.00"), (2.5, "2.50")),
    },
    "temperature": {
        "name": "Temperature",
        "minimum": 4000, "maximum": 10000, "step": 100, "decimals": 0, "suffix": " K",
        "ticks": ((4000, "4000 K"), (6500, "6500 K"), (10000, "10000 K")),
    },
}

PRESETS = [
    ("As shipped", "Neutral everything - the look the game was graded for.",
     dict(DEFAULTS)),
    ("Competitive edge",
     "Crisper contrast, cooler whites and extra colour separation for spotting targets.",
     {"saturation": 132, "contrast": 114, "brightness": 102, "gamma": 1.02,
      "temperature": 6900}),
    ("Cinematic", "Warm, rich and contrasty - made for single-player nights.",
     {"saturation": 118, "contrast": 108, "brightness": 98, "gamma": 1.04,
      "temperature": 6100}),
    ("Vivid", "Colour pushed hard without washing out the highlights.",
     {"saturation": 150, "contrast": 110, "brightness": 104, "gamma": 1.0,
      "temperature": 6600}),
    ("Midnight", "Dim, warm and gentle on the eyes for late sessions.",
     {"saturation": 104, "contrast": 96, "brightness": 86, "gamma": 1.08,
      "temperature": 5000}),
    ("Horror", "Lifted shadows with a colder, desaturated grade.",
     {"saturation": 86, "contrast": 122, "brightness": 112, "gamma": 0.94,
      "temperature": 6000}),
]

TITLES = {
    "display": ("Display",
                "Saturation, contrast and everything else - applied to the whole screen."),
    "presets": ("Presets", "Ready-made looks for whatever you're playing."),
    "profiles": ("Profiles", "Save a look, then let it follow your games."),
    "settings": ("Settings", "How AuroraFX behaves on this machine."),
}


class AuroraApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AuroraFX")
        self.configure(bg=theme.BG)
        self.geometry("1180x800")
        self.minsize(1020, 660)

        # Displays and their untouched ramps, so we can always put things back.
        self.monitors = gamma.enumerate_monitors()
        self.selected = {m.device_name for m in self.monitors}
        self.original_ramps: dict[str, list[int]] = {}
        for monitor in self.monitors:
            ramp = gamma.read_ramp(monitor)
            if ramp:
                self.original_ramps[monitor.device_name] = ramp

        data = profiles.load()
        self.profiles: list[dict] = data["profiles"]
        self.settings: dict = data["settings"]
        self.state: dict = dict(DEFAULTS)
        saved_last = {k: v for k, v in data.get("last", {}).items() if k in DEFAULTS}
        if saved_last:
            self.state.update(saved_last)

        # UI state
        self.sliders: dict[str, Slider] = {}
        self.value_labels: dict[str, tk.Label] = {}
        self.big_value: tk.Label | None = None
        self.scrolls: dict[str, ScrollFrame] = {}
        self.pages: dict[str, tk.Frame] = {}
        self.nav: dict[str, NavItem] = {}
        self._current_page = "display"
        self._comparing = False
        self._ramp = gamma.identity_ramp()
        self._active_game_profile: str | None = None
        self._base_before_game: dict | None = None

        self._build()

        self.bind("<Control-Shift-R>", lambda _e: self._reset())
        self.bind("<Control-Shift-r>", lambda _e: self._reset())
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.bind_all("<ButtonRelease-1>", self._end_compare, add="+")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.after(1200, self._poll_foreground)
        if self.settings.get("apply_last") and saved_last:
            self.after(300, self._apply)

    # ------------------------------------------------------------------ shell
    def _build(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        strip = tk.Canvas(self, height=3, bg=theme.BG, highlightthickness=0, bd=0)
        strip.grid(row=0, column=0, columnspan=2, sticky="ew")
        strip.bind("<Configure>", lambda e: theme.draw_gradient(
            strip, e.width, 3, theme.ACCENT, theme.ACCENT_2))

        sidebar = self._build_sidebar()
        sidebar.grid(row=1, column=0, sticky="ns")

        main = tk.Frame(self, bg=theme.BG)
        main.grid(row=1, column=1, sticky="nsew")
        main.grid_rowconfigure(1, weight=1)
        main.grid_columnconfigure(0, weight=1)

        self._build_header(main)

        host = tk.Frame(main, bg=theme.BG)
        host.grid(row=1, column=0, sticky="nsew", padx=(24, 18), pady=(0, 18))
        host.grid_rowconfigure(0, weight=1)
        host.grid_columnconfigure(0, weight=1)

        self.pages = {
            "display": self._build_display_page(host),
            "presets": self._build_presets_page(host),
            "profiles": self._build_profiles_page(host),
            "settings": self._build_settings_page(host),
        }
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")
        self._show_page("display")

    def _build_sidebar(self) -> tk.Frame:
        side = tk.Frame(self, bg=theme.SIDEBAR, width=216)
        side.pack_propagate(False)

        logo = tk.Frame(side, bg=theme.SIDEBAR)
        logo.pack(fill="x", padx=20, pady=(20, 26))
        tk.Label(logo, text="✦", font=theme.font(18, True), fg=theme.WHITE,
                 bg=theme.SIDEBAR).pack(side="left")
        tk.Label(logo, text="AuroraFX", font=theme.font(13, True), fg=theme.TEXT,
                 bg=theme.SIDEBAR).pack(side="left", padx=(8, 0))

        for key, glyph, text in (("display", "◉", "Display"),
                                 ("presets", "▤", "Presets"),
                                 ("profiles", "▣", "Profiles"),
                                 ("settings", "⚙", "Settings")):
            item = NavItem(side, glyph, text, lambda k=key: self._show_page(k))
            item.pack(fill="x", padx=10, pady=1)
            self.nav[key] = item

        footer = tk.Frame(side, bg=theme.SIDEBAR)
        footer.pack(side="bottom", fill="x", padx=22, pady=16)
        tk.Label(footer, text=f"v{APP_VERSION} · Windows", font=theme.font(8),
                 fg=theme.DIM, bg=theme.SIDEBAR).pack(anchor="w")
        tk.Label(footer, text="Gamma-ramp display tuning", font=theme.font(8),
                 fg=theme.DIM, bg=theme.SIDEBAR).pack(anchor="w")
        return side

    def _build_header(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=theme.BG)
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 14))
        header.grid_columnconfigure(0, weight=1)

        titles = tk.Frame(header, bg=theme.BG)
        titles.grid(row=0, column=0, sticky="w")
        self.title_label = tk.Label(titles, text="Display", font=theme.font(21, True),
                                    fg=theme.TEXT, bg=theme.BG)
        self.title_label.pack(anchor="w")
        self.subtitle_label = tk.Label(titles, text="", font=theme.font(9),
                                       fg=theme.MUTED, bg=theme.BG)
        self.subtitle_label.pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=theme.BG)
        right.grid(row=0, column=1, sticky="e")

        self.status = StatusPill(right, self._live_text())
        self.status.pack(side="left", padx=(0, 12))

        self.compare_btn = button(right, "Compare")
        self.compare_btn.pack(side="left", padx=(0, 8))
        self.compare_btn.bind("<ButtonPress-1>", self._start_compare)

        button(right, "Reset", self._reset).pack(side="left")

    def _show_page(self, key: str) -> None:
        self._current_page = key
        self.pages[key].tkraise()
        title, subtitle = TITLES[key]
        self.title_label.configure(text=title)
        self.subtitle_label.configure(text=subtitle)
        for name, item in self.nav.items():
            item.set_active(name == key)

    # ---------------------------------------------------------------- display
    def _build_display_page(self, host: tk.Frame) -> tk.Frame:
        page = tk.Frame(host, bg=theme.BG)
        scroll = ScrollFrame(page, bg=theme.BG)
        scroll.pack(fill="both", expand=True)
        self.scrolls["display"] = scroll
        body = scroll.body

        # -- Apply to -----------------------------------------------------
        apply_card = Card(body)
        apply_card.pack(fill="x", pady=(0, 14))
        head = tk.Frame(apply_card.body, bg=theme.PANEL)
        head.pack(fill="x")
        label(head, "Apply to", size=11, bold=True).pack(side="left")
        button(head, "Identify screens", self._identify, small=True).pack(side="right")
        label(apply_card.body, "Unticked monitors keep their own colours.", size=9,
              fg=theme.MUTED).pack(anchor="w", pady=(2, 12))

        self._monitor_host = tk.Frame(apply_card.body, bg=theme.PANEL)
        self._monitor_host.pack(fill="x")
        self._monitor_host.grid_columnconfigure(0, weight=1)
        self._monitor_host.grid_columnconfigure(1, weight=1)

        self._ticked_label = label(apply_card.body, "", size=9, fg=theme.MUTED)
        self._ticked_label.pack(anchor="w", pady=(12, 0))
        self._refresh_monitor_cards()

        # -- Saturation ---------------------------------------------------
        sat_card = Card(body)
        sat_card.pack(fill="x", pady=(0, 14))
        sat_head = tk.Frame(sat_card.body, bg=theme.PANEL)
        sat_head.pack(fill="x")
        label(sat_head, "Saturation", size=11, bold=True).pack(side="left")
        label(sat_head, "100 keeps the game's own look", size=9,
              fg=theme.MUTED).pack(side="right")

        value_row = tk.Frame(sat_card.body, bg=theme.PANEL)
        value_row.pack(fill="x", pady=(4, 0))
        self.big_value = tk.Label(value_row, text=f"{int(self.state['saturation'])}",
                                  font=theme.font(34, True), fg=theme.TEXT,
                                  bg=theme.PANEL)
        self.big_value.pack(side="left")
        tk.Label(value_row, text="%", font=theme.font(12, True), fg=theme.MUTED,
                 bg=theme.PANEL).pack(side="left", anchor="s", padx=(3, 0), pady=(0, 9))

        self._register_slider("saturation", sat_card.body).pack(fill="x")

        # -- Fine tune ----------------------------------------------------
        fine_card = Card(body)
        fine_card.pack(fill="x", pady=(0, 14))
        label(fine_card.body, "Fine tune", size=11, bold=True).pack(anchor="w")
        label(fine_card.body, "Contrast, brightness, gamma and colour temperature.",
              size=9, fg=theme.MUTED).pack(anchor="w", pady=(2, 10))

        for index, key in enumerate(("contrast", "brightness", "gamma", "temperature")):
            if index:
                tk.Frame(fine_card.body, height=1, bg=theme.BORDER).pack(fill="x",
                                                                        pady=(8, 2))
            row = tk.Frame(fine_card.body, bg=theme.PANEL)
            row.pack(fill="x", pady=(6, 0))
            top = tk.Frame(row, bg=theme.PANEL)
            top.pack(fill="x")
            label(top, SPECS[key]["name"], size=10).pack(side="left")
            value = label(top, self._format_value(key, self.state[key]), size=10,
                          bold=True)
            value.pack(side="right")
            self.value_labels[key] = value
            self._register_slider(key, row).pack(fill="x")

        label(body, "AuroraFX drives the display's gamma ramp - no overlay, no "
                    "injection, no admin rights.", size=8,
              fg=theme.DIM, bg=theme.BG).pack(anchor="w", padx=2, pady=(0, 14))

        # -- Info card ----------------------------------------------------
        info = Card(body, padding=20)
        info.pack(fill="x", pady=(0, 16))
        label(info.body, "Looks that follow you", size=11, bold=True).pack(anchor="w")
        label(info.body,
              "Save your favourite grade as a profile, attach it to a game's .exe, "
              "and AuroraFX switches the moment the game comes to the front - then "
              "puts things back when you alt-tab out.",
              size=9, fg=theme.MUTED, justify="left",
              wraplength=680).pack(anchor="w", pady=(4, 10))
        button(info.body, "Set up profiles", lambda: self._show_page("profiles"),
               primary=True).pack(anchor="w")
        return page

    def _refresh_monitor_cards(self) -> None:
        for child in self._monitor_host.winfo_children():
            child.destroy()

        if not self.monitors:
            label(self._monitor_host, "No displays were detected.", size=9,
                  fg=theme.MUTED).grid(row=0, column=0, sticky="w")
        for index, monitor in enumerate(self.monitors):
            card = tk.Frame(self._monitor_host, bg=theme.PANEL_2, highlightthickness=1,
                            highlightbackground=theme.BORDER)
            card.grid(row=index // 2, column=index % 2, sticky="ew",
                      padx=(0, 10) if index % 2 == 0 else (0, 0), pady=(0, 10))
            inner = tk.Frame(card, bg=theme.PANEL_2)
            inner.pack(fill="x", padx=12, pady=10)

            number = tk.Label(inner, text=str(monitor.index + 1),
                              font=theme.font(20, True), fg=theme.TEXT,
                              bg=theme.PANEL_2, width=2)
            number.pack(side="left")

            info = tk.Frame(inner, bg=theme.PANEL_2)
            info.pack(side="left", fill="x", expand=True)
            name = label(info, monitor.monitor_name, size=10, bold=True,
                         bg=theme.PANEL_2)
            name.pack(anchor="w")
            spec = monitor.resolution + (" · main" if monitor.primary else "")
            spec_label = label(info, spec, size=8, fg=theme.MUTED, bg=theme.PANEL_2)
            spec_label.pack(anchor="w")

            checkbox = CheckBox(inner, checked=monitor.device_name in self.selected,
                                bg=theme.PANEL_2,
                                command=lambda checked, m=monitor, c=card:
                                self._toggle_monitor(m, checked, c))
            checkbox.pack(side="right", padx=(8, 0))

            if monitor.device_name in self.selected:
                card.configure(highlightbackground=theme.ACCENT)
            for clickable in (card, inner, number, info, name, spec_label):
                clickable.configure(cursor="hand2")
                clickable.bind("<Button-1>", lambda _e, cb=checkbox: cb.toggle())

        self._update_ticked_label()

    def _toggle_monitor(self, monitor: gamma.Monitor, checked: bool,
                        card: tk.Frame) -> None:
        if checked:
            self.selected.add(monitor.device_name)
        else:
            self.selected.discard(monitor.device_name)
        card.configure(highlightbackground=theme.ACCENT if checked else theme.BORDER)
        self._update_ticked_label()
        self._apply()

    def _update_ticked_label(self) -> None:
        names = [f"Monitor {m.index + 1}" for m in self.monitors
                 if m.device_name in self.selected]
        text = ("Ticked: " + ", ".join(names)) if names else \
            "No monitors ticked - nothing will change."
        self._ticked_label.configure(text=text)

    def _identify(self) -> None:
        for monitor in self.monitors:
            top = tk.Toplevel(self)
            top.overrideredirect(True)
            top.configure(bg="#0d0d10")
            top.geometry(f"{monitor.width}x{monitor.height}+{monitor.x}+{monitor.y}")
            top.attributes("-topmost", True)
            try:
                top.attributes("-alpha", 0.9)
            except tk.TclError:
                pass
            wrap = tk.Frame(top, bg="#0d0d10")
            wrap.pack(expand=True)
            tk.Label(wrap, text=str(monitor.index + 1), font=theme.font(150, True),
                     fg=theme.WHITE, bg="#0d0d10").pack()
            tk.Label(wrap, text=f"{monitor.monitor_name} · {monitor.resolution}",
                     font=theme.font(12), fg=theme.MUTED,
                     bg="#0d0d10").pack(pady=(6, 0))
            top.bind("<Button-1>", lambda _e, t=top: t.destroy())
            top.after(1400, top.destroy)

    # --------------------------------------------------------------- presets
    def _build_presets_page(self, host: tk.Frame) -> tk.Frame:
        page = tk.Frame(host, bg=theme.BG)
        scroll = ScrollFrame(page, bg=theme.BG)
        scroll.pack(fill="both", expand=True)
        self.scrolls["presets"] = scroll
        body = scroll.body
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        for index, (name, description, values) in enumerate(PRESETS):
            card = Card(body, padding=16)
            card.grid(row=index // 2, column=index % 2, sticky="nsew",
                      padx=(0, 12) if index % 2 == 0 else (0, 0), pady=(0, 12))
            label(card.body, name, size=11, bold=True).pack(anchor="w")
            label(card.body, description, size=9, fg=theme.MUTED, justify="left",
                  wraplength=380).pack(anchor="w", pady=(4, 8))
            label(card.body, self._summary(values), size=8, fg=theme.DIM).pack(anchor="w")
            button(card.body, "Apply", lambda v=dict(values): self._set_state(v),
                   small=True, primary=True).pack(anchor="w", pady=(10, 0))
        return page

    # -------------------------------------------------------------- profiles
    def _build_profiles_page(self, host: tk.Frame) -> tk.Frame:
        page = tk.Frame(host, bg=theme.BG)
        scroll = ScrollFrame(page, bg=theme.BG)
        scroll.pack(fill="both", expand=True)
        self.scrolls["profiles"] = scroll
        body = scroll.body

        save_card = Card(body)
        save_card.pack(fill="x", pady=(0, 14))
        label(save_card.body, "Save the current look", size=11, bold=True).pack(anchor="w")
        label(save_card.body,
              "Give it a name, and optionally attach a game so it applies itself.",
              size=9, fg=theme.MUTED).pack(anchor="w", pady=(2, 12))

        form = tk.Frame(save_card.body, bg=theme.PANEL)
        form.pack(fill="x")
        form.grid_columnconfigure(1, weight=1)
        label(form, "Name", size=9, fg=theme.MUTED).grid(row=0, column=0, sticky="w",
                                                        pady=4)
        self.name_entry = self._entry(form)
        self.name_entry.grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=4,
                             ipady=4)
        label(form, "Game .exe", size=9, fg=theme.MUTED).grid(row=1, column=0,
                                                             sticky="w", pady=4)
        self.exe_entry = self._entry(form)
        self.exe_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=4, ipady=4)
        label(form, "Optional - for example cs2.exe or eldenring.exe", size=8,
              fg=theme.DIM).grid(row=2, column=1, sticky="w", padx=(12, 0))

        button(save_card.body, "Save profile", self._save_profile,
               primary=True).pack(anchor="w", pady=(12, 0))

        list_card = Card(body)
        list_card.pack(fill="x", pady=(0, 14))
        list_head = tk.Frame(list_card.body, bg=theme.PANEL)
        list_head.pack(fill="x")
        label(list_head, "Your profiles", size=11, bold=True).pack(side="left")
        auto = tk.Frame(list_head, bg=theme.PANEL)
        auto.pack(side="right")
        label(auto, "Auto-apply in games", size=9, fg=theme.MUTED).pack(
            side="left", padx=(0, 8))
        Toggle(auto, value=bool(self.settings.get("auto_switch")),
               command=self._set_auto_switch, bg=theme.PANEL).pack(side="left")
        label(list_card.body,
              "When a profile is attached to a game .exe, it applies as soon as that "
              "game is focused.", size=8, fg=theme.DIM).pack(anchor="w", pady=(2, 12))

        self.profiles_host = tk.Frame(list_card.body, bg=theme.PANEL)
        self.profiles_host.pack(fill="x")
        self._refresh_profiles()
        return page

    def _refresh_profiles(self) -> None:
        for child in self.profiles_host.winfo_children():
            child.destroy()
        if not self.profiles:
            label(self.profiles_host, "No profiles yet - save one above.", size=9,
                  fg=theme.MUTED).pack(anchor="w", pady=8)
            return
        for profile in self.profiles:
            row = tk.Frame(self.profiles_host, bg=theme.PANEL_2)
            row.pack(fill="x", pady=(0, 8))
            inner = tk.Frame(row, bg=theme.PANEL_2)
            inner.pack(fill="x", padx=12, pady=10)
            left = tk.Frame(inner, bg=theme.PANEL_2)
            left.pack(side="left", fill="x", expand=True)
            label(left, profile["name"], size=10, bold=True,
                  bg=theme.PANEL_2).pack(anchor="w")
            meta = self._summary(profile.get("settings", {}))
            if profile.get("exe"):
                meta += f"  ·  auto: {profile['exe']}"
            label(left, meta, size=8, fg=theme.MUTED,
                  bg=theme.PANEL_2).pack(anchor="w")
            button(inner, "Apply", lambda p=profile: self._apply_profile(p),
                   small=True).pack(side="right", padx=(6, 0))
            button(inner, "Delete", lambda p=profile: self._delete_profile(p),
                   small=True, danger=True).pack(side="right")

    def _entry(self, parent: tk.Widget) -> tk.Entry:
        return tk.Entry(parent, bg="#111114", fg=theme.TEXT,
                        insertbackground=theme.TEXT, relief="flat",
                        highlightthickness=1, highlightbackground=theme.BORDER,
                        highlightcolor=theme.ACCENT, font=theme.font(10))

    def _save_profile(self) -> None:
        name = self.name_entry.get().strip()
        if not name:
            self._set_status("Give the profile a name first", ok=False)
            return
        exe = self.exe_entry.get().strip().lower()
        if exe and not exe.endswith(".exe"):
            exe += ".exe"
        profile = {"name": name, "exe": exe, "settings": dict(self.state)}
        for index, existing in enumerate(self.profiles):
            if existing["name"] == name:
                self.profiles[index] = profile
                break
        else:
            self.profiles.append(profile)
        self.name_entry.delete(0, "end")
        self.exe_entry.delete(0, "end")
        self._refresh_profiles()
        self._persist()
        self._set_status(f"Saved profile: {name}")

    def _apply_profile(self, profile: dict) -> None:
        settings = {k: v for k, v in profile.get("settings", {}).items()
                    if k in DEFAULTS}
        self._set_state(settings)
        self._set_status(f"Profile applied: {profile['name']}")

    def _delete_profile(self, profile: dict) -> None:
        if not messagebox.askyesno("Delete profile",
                                  f"Delete “{profile['name']}”?", parent=self):
            return
        self.profiles = [p for p in self.profiles if p["name"] != profile["name"]]
        if self._active_game_profile == profile["name"]:
            self._active_game_profile = None
            self._base_before_game = None
        self._refresh_profiles()
        self._persist()

    def _set_auto_switch(self, value: bool) -> None:
        self.settings["auto_switch"] = bool(value)
        self._persist()
        self._set_status("Auto-apply in games: on" if value
                         else "Auto-apply in games: off")

    # -------------------------------------------------------------- settings
    def _build_settings_page(self, host: tk.Frame) -> tk.Frame:
        page = tk.Frame(host, bg=theme.BG)
        scroll = ScrollFrame(page, bg=theme.BG)
        scroll.pack(fill="both", expand=True)
        self.scrolls["settings"] = scroll
        body = scroll.body

        behaviour = Card(body)
        behaviour.pack(fill="x", pady=(0, 14))
        label(behaviour.body, "Behaviour", size=11, bold=True).pack(anchor="w")
        self._setting_row(
            behaviour.body, "Restore display on exit",
            "Puts your original colour calibration back when AuroraFX closes.",
            bool(self.settings.get("restore_on_exit", True)), self._set_restore_on_exit)
        tk.Frame(behaviour.body, height=1, bg=theme.BORDER).pack(fill="x", pady=8)
        self._setting_row(
            behaviour.body, "Apply last look on launch",
            "Re-applies the sliders from your previous session at startup.",
            bool(self.settings.get("apply_last", False)), self._set_apply_last)

        reset_card = Card(body)
        reset_card.pack(fill="x", pady=(0, 14))
        label(reset_card.body, "Display", size=11, bold=True).pack(anchor="w")
        label(reset_card.body,
              "Put every monitor back to its untouched state right now.",
              size=9, fg=theme.MUTED).pack(anchor="w", pady=(2, 10))
        button(reset_card.body, "Restore display now",
               self._restore_now).pack(anchor="w")

        about = Card(body)
        about.pack(fill="x", pady=(0, 14))
        label(about.body, f"AuroraFX v{APP_VERSION}", size=11, bold=True).pack(anchor="w")
        label(about.body,
              "A Windows display tuner built with Python and Tk. Your profiles and "
              "preferences live in:", size=9, fg=theme.MUTED,
              justify="left", wraplength=680).pack(anchor="w", pady=(4, 4))
        label(about.body, str(profiles.config_dir()), size=8, fg=theme.DIM).pack(
            anchor="w")
        button(about.body, "Open profiles folder",
               self._open_profiles_folder).pack(anchor="w", pady=(10, 0))

        keys = Card(body)
        keys.pack(fill="x", pady=(0, 16))
        label(keys.body, "Shortcuts", size=11, bold=True).pack(anchor="w")
        label(keys.body, "Ctrl + Shift + R   Reset every slider to neutral",
              size=9, fg=theme.MUTED).pack(anchor="w", pady=(4, 2))
        label(keys.body, "Hold Compare   Peek at your original display output",
              size=9, fg=theme.MUTED).pack(anchor="w")
        return page

    def _setting_row(self, parent: tk.Widget, title: str, subtitle: str,
                     value: bool, command) -> None:
        row = tk.Frame(parent, bg=theme.PANEL)
        row.pack(fill="x", pady=6)
        text = tk.Frame(row, bg=theme.PANEL)
        text.pack(side="left", fill="x", expand=True)
        label(text, title, size=10).pack(anchor="w")
        label(text, subtitle, size=8, fg=theme.MUTED).pack(anchor="w")
        Toggle(row, value=value, command=command, bg=theme.PANEL).pack(side="right")

    def _set_restore_on_exit(self, value: bool) -> None:
        self.settings["restore_on_exit"] = bool(value)
        self._persist()

    def _set_apply_last(self, value: bool) -> None:
        self.settings["apply_last"] = bool(value)
        self._persist()

    def _restore_now(self) -> None:
        self._set_state(dict(DEFAULTS))
        for monitor in self.monitors:
            ramp = self.original_ramps.get(monitor.device_name)
            if ramp is not None:
                gamma.write_ramp(monitor, ramp)
        self._set_status("Display restored to its original state")

    def _open_profiles_folder(self) -> None:
        try:
            os.startfile(str(profiles.config_dir()))
        except OSError:
            pass

    # ---------------------------------------------------------------- shared
    def _register_slider(self, key: str, parent: tk.Widget) -> Slider:
        spec = SPECS[key]
        slider = Slider(parent, minimum=spec["minimum"], maximum=spec["maximum"],
                        step=spec["step"], value=self.state[key],
                        ticks=spec["ticks"],
                        command=lambda value, k=key: self._on_slider(k, value))
        self.sliders[key] = slider
        return slider

    def _format_value(self, key: str, value: float) -> str:
        spec = SPECS[key]
        return f"{value:.{spec['decimals']}f}{spec['suffix']}"

    def _on_slider(self, key: str, value: float) -> None:
        self.state[key] = value
        if key == "saturation" and self.big_value is not None:
            self.big_value.configure(text=f"{int(value)}")
        else:
            value_label = self.value_labels.get(key)
            if value_label is not None:
                value_label.configure(text=self._format_value(key, value))
        self._apply()

    def _set_state(self, values: dict) -> None:
        for key, value in values.items():
            if key not in DEFAULTS:
                continue
            spec = SPECS[key]
            value = max(spec["minimum"], min(spec["maximum"], value))
            self.state[key] = value
            slider = self.sliders.get(key)
            if slider is not None:
                slider.set_value(value)
            if key == "saturation" and self.big_value is not None:
                self.big_value.configure(text=f"{int(value)}")
            else:
                value_label = self.value_labels.get(key)
                if value_label is not None:
                    value_label.configure(text=self._format_value(key, value))
        self._apply()

    def _summary(self, values: dict) -> str:
        merged = {**DEFAULTS, **{k: v for k, v in values.items() if k in DEFAULTS}}
        return (f"Sat {int(merged['saturation'])} · Con {int(merged['contrast'])} · "
                f"Bri {int(merged['brightness'])} · Gam {merged['gamma']:.2f} · "
                f"{int(merged['temperature'])} K")

    def _apply(self) -> None:
        if self._comparing:
            return
        ramp = gamma.build_ramp(**self.state)
        self._ramp = ramp
        failed = [m for m in self.monitors
                  if m.device_name in self.selected and not gamma.write_ramp(m, ramp)]
        if failed:
            names = ", ".join(m.monitor_name for m in failed)
            self._set_status(f"Couldn't change {names} - HDR or driver lock?", ok=False)
        else:
            self._set_status(self._live_text(), ok=True)

    def _live_text(self) -> str:
        if not self.monitors:
            return "No displays found"
        primary = next((m for m in self.monitors if m.primary), self.monitors[0])
        text = f"Live · Display {primary.index + 1} · {primary.width} × {primary.height}"
        if primary.refresh > 1:
            text += f", {primary.refresh} Hz"
        return text

    def _set_status(self, text: str, ok: bool = True) -> None:
        self.status.set(text, ok)

    def _start_compare(self, _event=None) -> None:
        if self._comparing:
            return
        self._comparing = True
        for monitor in self.monitors:
            if monitor.device_name in self.selected:
                ramp = self.original_ramps.get(monitor.device_name) \
                    or gamma.identity_ramp()
                gamma.write_ramp(monitor, ramp)
        self._set_status("Showing your original display output")

    def _end_compare(self, _event=None) -> None:
        if not self._comparing:
            return
        self._comparing = False
        self._apply()

    def _reset(self) -> None:
        self._set_state(dict(DEFAULTS))

    def _persist(self) -> None:
        try:
            profiles.save({"profiles": self.profiles, "settings": self.settings,
                           "last": dict(self.state)})
        except OSError:
            pass

    # ------------------------------------------------------------ background
    def _poll_foreground(self) -> None:
        try:
            exe = gamma.foreground_exe()
        except Exception:
            exe = None

        if self.settings.get("auto_switch"):
            match = None
            if exe:
                match = next((p for p in self.profiles
                              if p.get("exe") and p["exe"].lower() == exe), None)
            if match and self._active_game_profile != match["name"]:
                if self._active_game_profile is None:
                    self._base_before_game = dict(self.state)
                self._active_game_profile = match["name"]
                self._set_state({k: v for k, v in match.get("settings", {}).items()
                                 if k in DEFAULTS})
                self._set_status(f"Auto profile: {match['name']} · {exe}")
            elif not match and self._active_game_profile is not None:
                base = self._base_before_game or dict(DEFAULTS)
                self._active_game_profile = None
                self._base_before_game = None
                self._set_state(base)
                self._set_status(self._live_text())

        self.after(1500, self._poll_foreground)

    def _on_wheel(self, event) -> None:
        scroll = self.scrolls.get(self._current_page)
        if scroll is None:
            return
        x, y = self.winfo_pointerxy()
        sx, sy = scroll.canvas.winfo_rootx(), scroll.canvas.winfo_rooty()
        if sx <= x <= sx + scroll.canvas.winfo_width() and \
                sy <= y <= sy + scroll.canvas.winfo_height():
            scroll.canvas.yview_scroll(int(-event.delta / 120), "units")

    def _on_close(self) -> None:
        try:
            if self.settings.get("restore_on_exit", True):
                for monitor in self.monitors:
                    ramp = self.original_ramps.get(monitor.device_name)
                    if ramp is not None:
                        gamma.write_ramp(monitor, ramp)
            self._persist()
        finally:
            self.destroy()


def main() -> None:
    AuroraApp().mainloop()


if __name__ == "__main__":
    main()
