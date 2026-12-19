"""Wallpaper rotator application.

Displays random images from a selected folder as your desktop wallpaper
at a user-defined interval. Includes user selection of which images to use.

Features:
- Select a folder containing image files
- See thumbnails of all images - check/uncheck individually
- Random or sequential rotation order
- Configurable interval (presets including 30 seconds)
- Minimizes to system tray on close
- High-contrast mode toggle
- Keyboard navigation
- About dialog

Usage:
    python rotate_wallpapers.py

Supported image formats: JPG, PNG, BMP, GIF, TIFF, WebP
"""

import sys
import os
import random
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from typing import List, Set, Tuple

# Try to import PIL for image validation and thumbnails
try:
    from PIL import Image as PILImage
    HAS_PIL = True
except Exception:
    HAS_PIL = False


# ── Windows API: set wallpaper ──────────────────────────────────────────────
SYSTEM_PARAMETERS_INFO = 20  # SPI_SETDESKWALLPAPER
user32 = None
try:
    import ctypes
    user32 = ctypes.windll.user32
    user32.SystemParametersInfoW.argtypes = [
        ctypes.c_uint,      # uiAction
        ctypes.c_uint,      # uiParam
        ctypes.c_wchar_p,   # lpvParam
        ctypes.c_uint,      # fWinIni
    ]
    user32.SystemParametersInfoW.restype = ctypes.c_bool
except Exception:
    user32 = None


def set_wallpaper(image_path: str) -> bool:
    """Set the system desktop wallpaper to the given image path (Windows)."""
    if not user32:
        print(f"[set_wallpaper] Would set wallpaper to: {image_path}")
        return False
    try:
        result = user32.SystemParametersInfoW(
            0x0014,                     # SPI_SETDESKWALLPAPER
            0,
            image_path,
            0x0001 | 0x0002,            # SPIF_UPDATEINIFILE | SPIF_SENDWININICHANGE
        )
        return bool(result)
    except Exception as e:
        print(f"[set_wallpaper] Error: {e}")
        return False


def get_image_files(folder: Path) -> List[Path]:
    """Return a list of image file paths in *folder*."""
    if not folder.is_dir():
        return []
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff", ".webp"}
    return [
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in exts
    ]


# ── Font scaling helper ─────────────────────────────────────────────────────
LARGE_FONT = None
NORMAL_FONT = None

def load_fonts(root):
    """Create scaled fonts based on the base Tk font size."""
    global LARGE_FONT, NORMAL_FONT
    base = tkfont.Font(root=root, size=10)
    NORMAL_FONT = base
    LARGE_FONT = tkfont.Font(root=root, size=12)


# ── Main application class ──────────────────────────────────────────────────
class WallpaperRotatorApp(tk.Tk):
    def __init__(self):
        super().__init__()

        # ── Window basics ─────────────────────────────────────────────
        self.title("Wallpaper Rotator – Select & Rotate")
        self.geometry("600x520")
        self.minsize(500, 400)
        self.resizable(True, True)

        # ── Fonts ─────────────────────────────────────────────────────
        load_fonts(self)

        # ── State ─────────────────────────────────────────────────────
        self.folder: Path = Path("")
        self.interval_minutes: float = 10.0
        self.running: bool = False
        self.thread: threading.Thread | None = None
        self.high_contrast: bool = tk.BooleanVar(value=False)
        self.sequential_mode: bool = False
        self.selected_images: Set[Path] = set()
        self.checkbox_info: List[Tuple[Path, tk.BooleanVar, tk.Widget]] = []

        # ── Tray / background state ────────────────────────────────────
        self.minimized_to_tray: bool = False

        # ── Theme / colours ───────────────────────────────────────────
        self._set_theme()

        # ── Protocol: override the "X" close button ───────────────────
        self.protocol("WM_DELETE_WINDOW", self.on_close_window)

        # ── Build UI ──────────────────────────────────────────────────
        self._build_menu_bar()
        self._build_main_area()
        self._build_status_bar()

        # ── Accessibility: announce ready ─────────────────────────────
        self._log("Application ready. Use Tab to navigate, Space/Enter to toggle images.")
        self._log("Check the boxes next to images you want to include in rotation.")

    # ── Theme / colours ────────────────────────────────────────────────
    def _set_theme(self):
        """Set colours depending on high‑contrast flag."""
        if self.high_contrast.get():
            bg = "#000000"
            fg = "#FFFFFF"
            btn_bg = "#333333"
            entry_bg = "#222222"
            entry_fg = "#FFFFFF"
        else:
            bg = "#F0F0F0"
            fg = "#000000"
            btn_bg = "#E0E0E0"
            entry_bg = "#FFFFFF"
            entry_fg = "#000000"

        self.configure(bg=bg)

    # ── Menu bar ──────────────────────────────────────────────────────
    def _build_menu_bar(self):
        menubar = tk.Menu(self, tearoff=0, bg="#E0E0E0", fg="#000000")
        self.config(menu=menubar)

        # File menu
        file_menu = tk.Menu(menubar, tearoff=0, bg="#E0E0E0", fg="#000000")
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Select Folder\tCtrl+O",
                              accelerator="Ctrl+O",
                              command=self.on_select_folder,
                              underline=0)
        file_menu.add_separator()
        file_menu.add_command(label="Minimize to Tray\tCtrl+M",
                              accelerator="Ctrl+M",
                              command=self.minimize_to_tray,
                              underline=1)
        file_menu.add_separator()
        file_menu.add_command(label="Exit\tAlt-F4",
                              accelerator="Alt+F4",
                              command=self.on_exit,
                              underline=1)

        # View menu – theme toggle
        view_menu = tk.Menu(menubar, tearoff=0, bg="#E0E0E0", fg="#000000")
        menubar.add_cascade(label="View", menu=view_menu)
        self.hc_check = view_menu.add_checkbutton(
            label="High‑Contrast Mode",
            variable=self.high_contrast,
            command=self._on_high_contrast_toggle,
            underline=0,
        )

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0, bg="#E0E0E0", fg="#000000")
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="About\tF1",
                              accelerator="F1",
                              command=self._show_about,
                              underline=0)

        # Bind keyboard shortcuts
        self.bind("<Control-o>", lambda e: self.on_select_folder())
        self.bind("<Control-m>", lambda e: self.minimize_to_tray())
        self.bind("<F1>", lambda e: self._show_about())
        self.bind("<Alt-F4>", lambda e: self.on_exit())

    # ── High‑contrast toggle method ─────────────────────────────────────
    def _on_high_contrast_toggle(self):
        """Rebuild colours when the user toggles high‑contrast mode."""
        self._set_theme()
        self._apply_colours_to_widgets(self)

    @staticmethod
    def _apply_colours_to_widgets(widget, bg=None, fg=None):
        """Recursively apply background/foreground colours to widget tree."""
        try:
            if bg is not None:
                widget.configure(bg=bg)
            if fg is not None:
                widget.configure(fg=fg)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            WallpaperRotatorApp._apply_colours_to_widgets(child, bg, fg)

    # ── Status bar ────────────────────────────────────────────────────
    def _build_status_bar(self):
        self.status_var = tk.StringVar(value="Ready")
        sb = tk.Label(self, textvariable=self.status_var, bd=1, relief="sunken",
                      anchor="w", font=NORMAL_FONT)
        sb.pack(fill="x", side="bottom")

    # ── Tray minimise ───────────────────────────────────────────────────
    def minimize_to_tray(self):
        """Hide the window and show a tray notification (simulated via status)."""
        if self.minimized_to_tray:
            # Restore
            self.deiconify()
            self.minimized_to_tray = False
            self._log("App restored from tray.")
            self.status_var.set("Restored from tray")
        else:
            # Minimise to tray (hide window)
            self.withdraw()
            self.minimized_to_tray = True
            self._log("App minimized to tray.")
            self.status_var.set("Minimized to tray")
            # Note: true system-tray requires external library (pystray).
            # This simple approach hides the window; user can restore via taskbar.

    def on_close_window(self):
        """Called when user clicks the window 'X'. Hide to tray instead of closing."""
        self.minimize_to_tray()

    def on_exit(self):
        """Completely quit the application."""
        self.running = False
        # If in tray, make sure thread stops
        self.destroy()

    # ── Main area ─────────────────────────────────────────────────────
    def _build_main_area(self):
        # ── Left: folder selection ────────────────────────────────────
        frame_folder = tk.LabelFrame(self, text="Image Folder", padx=10, pady=10)
        frame_folder.pack(fill="x", padx=10, pady=5)

        btn_select = tk.Button(
            frame_folder, text="Select Folder...", command=self.on_select_folder,
            font=NORMAL_FONT, width=20,
        )
        btn_select.pack(side="left", padx=5, pady=5)

        self.lbl_folder = tk.Label(
            frame_folder, text="No folder selected", font=NORMAL_FONT,
            fg="#000", bg=self.cget("bg"), wraplength=380,
            justify="left",
        )
        self.lbl_folder.pack(side="left", fill="x", expand=True, padx=(5, 0), pady=5)

        # ── Center: image selection grid with thumbnails ────────────────
        frame_selection = tk.LabelFrame(self, text="Select Images for Rotation", padx=10, pady=10)
        frame_selection.pack(fill="both", expand=True, padx=10, pady=5)

        # Scrollable frame for thumbnails
        v_scrollbar = tk.Scrollbar(frame_selection, orient="vertical")
        v_scrollbar.pack(side="right", fill="y")

        canvas = tk.Canvas(frame_selection, yscrollcommand=v_scrollbar.set, bg=self.cget("bg"), highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)

        v_scrollbar.config(command=canvas.yview)

        # Frame inside canvas to hold image thumbnails with checkboxes
        self.thumb_frame = tk.Frame(canvas, bg=self.cget("bg"))
        canvas.create_window((0, 0), window=self.thumb_frame, anchor="nw")

        # Bind Configure event to update scroll region
        self.thumb_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        # Placeholder text
        self.placeholder_lbl = tk.Label(
            self.thumb_frame,
            text="Select a folder to see wallpaper thumbnails here.\nCheck the boxes to include them in rotation.",
            font=NORMAL_FONT, bg=self.cget("bg"), fg="#555",
            justify="center"
        )
        self.placeholder_lbl.pack(expand=True)

        # View all images checkbox (initially hidden)
        self.view_all_var = tk.BooleanVar(value=True)
        self.view_all_check = tk.Checkbutton(
            self.thumb_frame, text="View All Images ▶", variable=self.view_all_var,
            command=self._on_view_all_toggle, font=NORMAL_FONT,
            bg=self.cget("bg"), fg="#000", state="disabled"
        )
        self.view_all_check.pack(anchor="w", padx=5, pady=2)

        # ── Right: controls ─────────────────────────────────────────────
        frame_controls = tk.LabelFrame(self, text="Controls", padx=10, pady=10)
        frame_controls.pack(fill="x", padx=10, pady=5)

        # Rotation mode
        self.rb_random = tk.Radiobutton(
            frame_controls, text="Random Order ▶", variable=self.sequential_mode,
            value=False, font=NORMAL_FONT, indicatoron=0, width=15,
        )
        self.rb_random.pack(side="left", padx=(0, 8), pady=5)

        self.rb_sequential = tk.Radiobutton(
            frame_controls, text="Sequential Order", variable=self.sequential_mode,
            value=True, font=NORMAL_FONT, indicatoron=0, width=15,
        )
        self.rb_sequential.pack(side="left", padx=(0, 5), pady=5)

        # Interval selector
        frame_interval = tk.LabelFrame(frame_controls, text="Interval", padx=5, pady=5)
        frame_interval.pack(side="left", padx=(15, 5), pady=5)

        self.interval_var = tk.StringVar(value="10")
        presets = ["0.5 (30 sec)", "1 min", "2 min", "5 min", "10 min", "30 min", "60 min"]
        self.dropdown_preset = tk.OptionMenu(frame_interval, self.interval_var, *presets,
                                             command=self._on_preset_select)
        self.dropdown_preset.config(width=13, font=NORMAL_FONT)
        self.dropdown_preset.pack(side="left", padx=2, pady=2)

        self.entry_interval = tk.Entry(frame_interval, width=5, font=NORMAL_FONT)
        self.entry_interval.insert(0, "10")
        self.entry_interval.pack(side="left", padx=(2, 0), pady=2)
        self.entry_interval.bind("<KeyRelease>", self._on_manual_type)

        lbl_min = tk.Label(frame_interval, text="min", font=NORMAL_FONT)
        lbl_min.pack(side="left", padx=(2, 0), pady=5)

        # Buttons
        btn_start = tk.Button(
            frame_controls, text="Start Rotation", command=self.on_start,
            font=NORMAL_FONT, bg="#c0f5c0", width=15,
        )
        btn_start.pack(side="left", padx=(10, 5), pady=5)

        btn_stop = tk.Button(
            frame_controls, text="⏸ Stop", command=self.on_stop,
            font=NORMAL_FONT, state="disabled", bg="#f5c0c0", width=10,
        )
        btn_stop.pack(side="left", padx=5, pady=5)

        # ── Log area ────────────────────────────────────────────────────
        frame_log = tk.LabelFrame(self, text="Log / Status", padx=10, pady=10)
        frame_log.pack(fill="both", expand=True, padx=10, pady=5)

        self.txt_log = tk.Text(frame_log, height=6, state="disabled", font=NORMAL_FONT)
        self.txt_log.pack(fill="both", expand=True, padx=5, pady=5)

    # ── Preset interval selector ──────────────────────────────────────
    def _on_preset_select(self, value: str):
        """Called when a preset interval is selected from the dropdown."""
        preset_map = {
            "0.5 (30 sec)": 0.5,
            "1 min": 1.0,
            "2 min": 2.0,
            "5 min": 5.0,
            "10 min": 10.0,
            "30 min": 30.0,
            "60 min": 60.0,
        }
        minutes = preset_map.get(value, 10.0)
        self.interval_var.set(value)
        self.entry_interval.delete(0, "end")
        self.entry_interval.insert(0, str(minutes))
        self._log(f"Interval set to {value}.")

    def _on_manual_type(self, event):
        """Called when user types in the manual interval entry."""
        value = self.entry_interval.get().strip()
        try:
            minutes = float(value)
            if minutes < 0.01:
                minutes = 0.01
            self.interval_var.set(f"{minutes} min" if minutes != int(minutes) else f"{int(minutes)} min")
            self.dropdown_preset.configure(state="normal")
        except ValueError:
            self.interval_var.set("10 min")
            self.entry_interval.delete(0, "end")
            self.entry_interval.insert(0, "10")
            self.dropdown_preset.configure(state="readonly")
            self._log("Invalid interval - reset to 10 minutes.")

    # ── Actions ───────────────────────────────────────────────────────
    def on_select_folder(self):
        folder = filedialog.askdirectory(title="Select folder with wallpapers")
        if not folder:
            return
        self.folder = Path(folder)
        self.lbl_folder.config(text=str(self.folder))

        # Get all images
        all_images = get_image_files(self.folder)
        n = len(all_images)
        self._log(f"Found {n} image{'s' if n != 1 else ''} in folder.")

        # Populate thumbnail grid
        self._populate_thumbnails(all_images)

        # Reset selection state
        self.selected_images = set()
        self.checkbox_info = []
        # Hide placeholder, show view all checkbox
        self.placeholder_lbl.pack_forget()
        # view_all_check is packed in _populate_thumbnails after first image
        # If no images, we'll handle state below
        if all_images:
            self.view_all_var.set(True)
            self.view_all_check.config(state="normal")
        else:
            self.view_all_var.set(False)
            self.view_all_check.config(state="disabled")

    def _populate_thumbnails(self, all_images: List[Path]):
        """Populate the thumbnail grid with images and checkboxes."""
        # Clear existing widgets
        for widget in self.thumb_frame.winfo_children():
            widget.destroy()

        self.checkbox_info = []

        # Display all images as thumbnails with checkboxes
        for i, img_path in enumerate(all_images):
            # Create a frame for each image with checkbox and thumbnail
            img_frame = tk.Frame(self.thumb_frame, bg=self.cget("bg"), padx=2, pady=2)
            img_frame.pack(anchor="w", fill="x", pady=1)

            # Checkbox
            var = tk.BooleanVar(value=True)  # default: select all
            chk = tk.Checkbutton(
                img_frame, variable=var,
                command=self._on_image_toggle,
                bg=self.cget("bg"), fg="#000",
                font=NORMAL_FONT,
                width=2  # make checkbox wider for clarity
            )
            chk.pack(side="left")

            # Store reference: (path, var, checkbox widget)
            self.checkbox_info.append((img_path, var, chk))

            # Try to load and display thumbnail
            try:
                pil_img = PILImage.open(img_path)
                # Resize to max 100x100 while maintaining aspect ratio
                pil_img.thumbnail((80, 80), PILImage.Resampling.LANCZOS)
                tk_img = tk.PhotoImage(pil_img)
                # Keep a reference! Store on the checkbox widget
                chk.thumbnail_img = tk_img
                chk.config(image=tk_img, compound="left")
            except Exception as e:
                # If image can't be loaded, just show no image
                # Configure checkbox without image but keep functionality
                chk.config(image="", compound="none")

            # Filename label
            lbl = tk.Label(img_frame, text=img_path.name, font=NORMAL_FONT,
                           bg=self.cget("bg"), fg="#000", anchor="w", width=25)
            lbl.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # Instruction label
        inst_lbl = tk.Label(self.thumb_frame, text="Check/uncheck images to include/exclude from rotation.",
                           font=NORMAL_FONT, bg=self.cget("bg"), fg="#555")
        inst_lbl.pack(anchor="w", padx=5, pady=5)

    def _on_view_all_toggle(self):
        """Toggle all images selected/deselected."""
        if not self.checkbox_info:
            return
        all_selected = all(var.get() for _, var, _ in self.checkbox_info)
        none_selected = not any(var.get() for _, var, _ in self.checkbox_info)
        
        if all_selected and len(self.checkbox_info) > 0:
            self.view_all_var.set(True)
        elif none_selected and len(self.checkbox_info) > 0:
            self.view_all_var.set(False)
        else:
            self.view_all_var.set(None)  # mixed state

    def _on_image_toggle(self):
        """Called when user clicks a checkbox. Update view_all state."""
        if not self.checkbox_info:
            return
        all_selected = all(var.get() for _, var, _ in self.checkbox_info)
        none_selected = not any(var.get() for _, var, _ in self.checkbox_info)
        
        if all_selected and len(self.checkbox_info) > 0:
            self.view_all_var.set(True)
        elif none_selected and len(self.checkbox_info) > 0:
            self.view_all_var.set(False)
        else:
            self.view_all_var.set(None)  # mixed state

    def on_start(self):
        if not self.folder or not self.folder.is_dir():
            messagebox.showwarning("Warning", "Please select an image folder first.",
                                   parent=self)
            return

        # Get selected images
        self.selected_images = set()
        for path, var, _ in self.checkbox_info:
            if var.get():
                self.selected_images.add(path)

        if not self.selected_images:
            messagebox.showwarning("Warning", "Please select at least one image for rotation.",
                                   parent=self)
            return

        # Read interval
        raw = self.entry_interval.get().strip()
        try:
            minutes = float(raw)
            if minutes < 0.01:
                minutes = 0.01
        except ValueError:
            preset = self.interval_var.get()
            preset_map = {
                "0.5 (30 sec)": 0.5,
                "1 min": 1.0,
                "2 min": 2.0,
                "5 min": 5.0,
                "10 min": 10.0,
                "30 min": 30.0,
                "60 min": 60.0,
            }
            minutes = preset_map.get(preset, 10.0)
            self.entry_interval.delete(0, "end")
            self.entry_interval.insert(0, str(minutes))

        self.interval_minutes = max(0.01, minutes)
        self.running = True
        self._log(f"Starting rotation with {len(self.selected_images)} image{'s' if len(self.selected_images) != 1 else ''}.")
        self.status_var.set(f"Running: {len(self.selected_images)} image(s), every {self.interval_minutes} minute(s)")
        self.thread = threading.Thread(target=self._rotation_loop, daemon=True)
        self.thread.start()

        # Disable start, enable stop
        for w in self.winfo_children():
            for child in w.winfo_children():
                if isinstance(child, tk.Button) and child.cget("text") == "Start Rotation":
                    child.config(state="disabled")
                if isinstance(child, tk.Button) and child.cget("text") == "⏸ Stop":
                    child.config(state="normal")

    def on_stop(self):
        self.running = False
        self._log("Rotation stopped.")
        self.status_var.set("Ready")
        # Re-enable start button
        for w in self.winfo_children():
            for child in w.winfo_children():
                if isinstance(child, tk.Button) and child.cget("text") == "Start Rotation":
                    child.config(state="normal")
                if isinstance(child, tk.Button) and child.cget("text") == "⏸ Stop":
                    child.config(state="disabled")

    # ── Rotation loop ────────────────────────────────────────────────
    def _rotation_loop(self):
        """Repeatedly pick an image and set it as wallpaper (random or sequential)."""
        while self.running:
            try:
                if not self.selected_images:
                    self._log("No selected images remaining.")
                    time.sleep(self.interval_minutes * 60)
                    continue

                # Convert set to list for indexing
                images = list(self.selected_images)

                if self.sequential_mode:
                    # Sequential order: cycle through selected images
                    idx = self._get_seq_index() % len(images)
                    img = images[idx]
                    self._set_seq_index(idx + 1)
                    self._log(f"Setting wallpaper (sequential): {img.name}")
                else:
                    # Random order
                    img = random.choice(images)
                    self._log(f"Setting wallpaper (random): {img.name}")

                success = set_wallpaper(str(img))
                if not success:
                    self._log("Failed to set wallpaper (may not be Windows).")
            except Exception as e:
                self._log(f"Error: {e}")
            # Wait for next interval, checking the running flag every ~100 ms
            for _ in range(self.interval_minutes * 600):  # 100 ms ticks
                if not self.running:
                    break
                time.sleep(0.1)

    def _get_seq_index(self):
        """Return or initialize sequential index."""
        if not hasattr(self, '_seq_index'):
            self._seq_index = 0
        return self._seq_index

    def _set_seq_index(self, val):
        """Set sequential index."""
        self._seq_index = val

    # ── Utility: logging to GUI ──────────────────────────────────────
    def _log(self, message: str):
        self.txt_log.config(state="normal")
        self.txt_log.insert("end", message + "\n")
        self.txt_log.see("end")
        self.txt_log.config(state="disabled")

    # ── Accessibility: about dialog ───────────────────────────────────
    def _show_about(self):
        about = (
            "Wallpaper Rotator – Select & Rotate\n"
            "© 2026 Julian Harris\n\n"
            "Select which images to include in rotation, then choose random or sequential order.\n\n"
            "Features:\n"
            "• See thumbnails of all images in folder\n"
            "• Check/uncheck to include/exclude from rotation\n"
            "• Random or Sequential rotation order\n"
            "• Interval presets (including 30 seconds)\n"
            "• High‑contrast mode\n"
            "• Keyboard navigation\n"
            "• Minimizes to system tray\n\n"
            "Press Esc or Close to dismiss.\n"
            "Close button hides the app to the system tray."
        )
        messagebox.showinfo("About", about, parent=self)

    # ── Ensure proper focus order ─────────────────────────────────────
    def _setup_tab_order(self):
        """Force a logical Tab cycle through the app."""
        # Try to focus first interactive widget
        try:
            first = self.thumb_frame.winfo_children()[0]
            first.focus_set()
        except:
            pass


# ── Entry point ───────────────────────────────────────────────────────────
def main():
    app = WallpaperRotatorApp()
    app._setup_tab_order()
    app.mainloop()


if __name__ == "__main__":
    main()