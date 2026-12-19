# AuroraFX

A dark, PlexusX-style display tuner for Windows. It changes the whole screen -
including most fullscreen games - through the display driver's gamma ramp, with
no overlay, no process injection and no administrator rights.

## Features

- **Per-monitor control** - tick which displays the look applies to.
- **Saturation, contrast, brightness, gamma and colour temperature** sliders that
  apply live.
- **Compare** - hold the button to peek at your untouched display output.
- **Presets** - six ready-made looks (Competitive, Cinematic, Vivid, Midnight,
  Horror and neutral).
- **Profiles** - save the current look, attach it to a game `.exe`, and AuroraFX
  switches automatically when that game is focused (and restores your look when
  you alt-tab out).
- **Safe by default** - your original calibration is captured at startup and put
  back when the app closes, or whenever you press *Restore display now*.

## Requirements

- Windows 10 or 11
- Python 3.10+ with Tkinter (included in the standard python.org installer)

## Run

```bat
cd AuroraFX
run.bat
```

or

```bat
python app.py
```

## How it works

Each monitor's gamma ramp is a 3 × 256 lookup table applied by the display
hardware. `gamma.py` builds a ramp from the sliders (brightness → contrast → gamma
→ colour response → temperature) and pushes it with `SetDeviceGammaRamp`. The
original ramp is read first with `GetDeviceGammaRamp`, so it can always be
restored.

A gamma ramp is per-channel, so it cannot perform a true cross-channel saturation
matrix. Saturation here is a per-channel response curve that increases colour
separation in the same direction as a real saturation control - close in feel,
not identical in maths.

## Notes and limitations

- **HDR mode** - Windows blocks gamma-ramp changes while HDR is enabled; turn HDR
  off for the game/display to use AuroraFX.
- Some drivers refuse extreme ramps. The header status shows when a monitor could
  not be changed.
- Fullscreen-exclusive games usually still see the ramp because it is applied at
  the display level.
- Profiles and preferences are stored in `%APPDATA%\AuroraFX\profiles.json`.

## Project layout

| File          | Purpose                                             |
| ------------- | --------------------------------------------------- |
| `app.py`      | UI and application logic                            |
| `gamma.py`    | Windows display API, ramp maths, foreground app     |
| `widgets.py`  | Hand-drawn Tk widgets (slider, checkbox, toggle...)  |
| `theme.py`    | Palette, fonts and gradient helper                   |
| `profiles.py` | JSON persistence for profiles and settings          |
