# Wallpaper Rotator – Select & Rotate

## Overview
A Tkinter-based application that lets you select which images from a folder to use as rotating wallpapers, with random or sequential order and configurable intervals.

## Features
- ✅ **Select individual images** – check/uncheck thumbnails to include/exclude from rotation
- ✅ **Random or Sequential order** – choose rotation mode via radio buttons
- ✅ **Interval presets** – including 30 seconds (0.5 min), 1 min, 2 min, 5 min, 10 min, 30 min, 60 min
- ✅ **Manual interval entry** – type custom values
- ✅ **Runs without CMD window** – double-click `run-hidden.vbs`
- ✅ **High-contrast mode toggle**
- ✅ **Keyboard navigation** – Tab, Ctrl+O, Ctrl+M, F1
- ✅ **Minimizes to system tray** on close
- ✅ **About dialog** – F1

## Quick Start

### Option 1: Run without CMD window (recommended)
1. Double-click `run-hidden.vbs`
2. The wallpaper rotator starts silently in the background
3. No Command Prompt window appears
4. To exit: right-click the taskbar icon and select "Exit", or use `File → Exit` in the app menu

### Option 2: Standard batch launcher
Double-click `rotate-wallpapers.bat` – this opens a CMD window briefly then closes it after the app starts.

### Option 3: Direct Python launch
Double-click `rotate_wallpapers.py` – same as Option 2.

## How to Use

### 1. Select Folder
- Click **"Select Folder..."** (or press `Ctrl+O`) and choose a directory with your wallpaper images

### 2. Select Images for Rotation
- Thumbnails of all images in the folder are displayed
- **Check** the boxes next to images you want to include in rotation
- **Uncheck** images you want to exclude
- **View All ▶** checkbox selects/deselects all at once

### 3. Choose Rotation Mode
- **Random Order ▶** (default): picks a random selected image each time
- **Sequential Order**: cycles through selected images in folder order

### 4. Set Interval
- **Dropdown presets**: 0.5 (30 sec), 1 min, 2 min, 5 min, 10 min, 30 min, 60 min
- **Manual entry**: Type custom values (e.g., `0.5`, `1`, `2.5`, `15`)
- Default: 10 minutes

### 5. Start Rotation
- Click **"Start Rotation ▶"** (or press `Space`/`Enter`)
- The wallpaper changes at the set interval, using only your selected images

### 6. Control the App
- **Minimize to tray**: Click the window's **X button** – app hides to system tray
- **Restore**: Click the app icon in the Windows taskbar
- **Stop**: Click **"⏸ Stop"** or use `File → Exit` (or `Alt+F4` twice)

## Supported Image Formats
JPG, JPEG, PNG, BMP, GIF, TIFF, WebP

## Interval Presets
| Preset | Duration |
|--------|----------|
| 0.5 (30 sec) | 30 seconds |
| 1 min | 1 minute |
| 2 min | 2 minutes |
| 5 min | 5 minutes |
| 10 min | 10 minutes (default) |
| 30 min | 30 minutes |
| 60 min | 1 hour |

## Launchers Included

| File | What Happens |
|------|--------------|
| `rotate-wallpapers.bat` | Opens CMD window briefly |
| `rotate_wallpapers.py` | Opens CMD briefly |
| **`run-hidden.vbs`** | **No CMD window - launches directly** ✅ |

## Technical Notes
- The app uses Windows API (`user32.dll`) to set wallpaper natively on Windows 10/11
- `pythonw.exe` is used for the "no CMD window" mode
- Full keyboard accessibility: `Tab` navigation, `Ctrl+O` (folder), `Ctrl+M` (minimize), `F1` (about)
- High-contrast mode: `View → High-Contrast Mode` toggles black/white colour scheme
- Rotation modes: Random (default) or Sequential (cycles selected images in folder order)
- Users can check/uncheck individual thumbnails to include/exclude from rotation

## File Layout

| File | Purpose |
|------|---------|
| `rotate_wallpapers.py` | Main application (Tkinter GUI + all features) |
| `rotate-wallpapers.bat` | Standard batch launcher |
| `run-hidden.vbs` | **No-CMD launcher** (recommended - double-click to use) |
| `app.py` | Existing FastAPI backend |
| `README.md` | This documentation |