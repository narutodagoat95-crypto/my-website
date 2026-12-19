"""Windows display control: monitor enumeration, gamma ramps and foreground app detection.

The gamma ramp is a per-channel lookup table owned by the display driver. It lets
AuroraFX change the whole screen (including most fullscreen games) without injecting
into any process and without administrator rights.

Saturation note: a gamma ramp is per-channel, so a true cross-channel saturation matrix
is not possible with this API. AuroraFX approximates it with a per-channel response
curve, which pushes colours apart in the same direction as a saturation control.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

RAMP_SIZE = 256
_Ramp = wintypes.WORD * RAMP_SIZE
_GammaRamp = _Ramp * 3

ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                      ctypes.POINTER(_DISPLAY_DEVICEW), wintypes.DWORD]
user32.EnumDisplayDevicesW.restype = wintypes.BOOL
user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.POINTER(_DEVMODEW)]
user32.EnumDisplaySettingsW.restype = wintypes.BOOL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

gdi32.CreateDCW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                           ctypes.c_void_p]
gdi32.CreateDCW.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.SetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.SetDeviceGammaRamp.restype = wintypes.BOOL
gdi32.GetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.GetDeviceGammaRamp.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                               wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


@dataclass
class Monitor:
    index: int
    device_name: str
    adapter: str
    monitor_name: str
    width: int
    height: int
    refresh: int
    x: int
    y: int
    primary: bool

    @property
    def resolution(self) -> str:
        text = f"{self.width} × {self.height}"
        if self.refresh > 1:
            text += f" · {self.refresh} Hz"
        return text


def enumerate_monitors() -> list[Monitor]:
    """List every display attached to the Windows desktop, left to right."""
    monitors: list[Monitor] = []
    seen: set[str] = set()
    index = 0
    while True:
        device = _DISPLAY_DEVICEW()
        device.cb = ctypes.sizeof(device)
        if not user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
            break
        index += 1
        name = device.DeviceName
        if not (device.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP) or name in seen:
            continue
        mode = _DEVMODEW()
        mode.dmSize = ctypes.sizeof(mode)
        if not user32.EnumDisplaySettingsW(name, ENUM_CURRENT_SETTINGS, ctypes.byref(mode)):
            continue
        seen.add(name)

        monitor_name = ""
        mon = _DISPLAY_DEVICEW()
        mon.cb = ctypes.sizeof(mon)
        if user32.EnumDisplayDevicesW(name, 0, ctypes.byref(mon), 0):
            monitor_name = mon.DeviceString.strip()
        adapter = device.DeviceString.strip()
        if not monitor_name or monitor_name.lower() == "generic pnp monitor":
            monitor_name = adapter or f"Display {len(monitors) + 1}"

        monitors.append(Monitor(
            index=len(monitors),
            device_name=name,
            adapter=adapter,
            monitor_name=monitor_name,
            width=mode.dmPelsWidth,
            height=mode.dmPelsHeight,
            refresh=mode.dmDisplayFrequency,
            x=mode.dmPositionX,
            y=mode.dmPositionY,
            primary=(mode.dmPositionX == 0 and mode.dmPositionY == 0),
        ))

    monitors.sort(key=lambda m: (m.x, m.y))
    for i, monitor in enumerate(monitors):
        monitor.index = i
    return monitors


def identity_ramp() -> list[int]:
    return [i * 257 for i in range(RAMP_SIZE)] * 3


def build_ramp(saturation: float = 100, contrast: float = 100, brightness: float = 100,
               gamma: float = 1.0, temperature: float = 6500) -> list[int]:
    """Turn the sliders into a 768-entry (3 x 256) gamma ramp.

    All controls are neutral at 100 / 100 / 100 / 1.0 / 6500 K.
    """
    sat = max(0.0, saturation) / 100.0
    con = max(0.0, contrast) / 100.0
    bri = max(0.0, brightness) / 100.0
    gam = max(0.1, gamma)
    warmth = (6500.0 - temperature) / 2500.0

    channel_gain = (1.0 + 0.12 * warmth, 1.0, 1.0 - 0.12 * warmth)
    values: list[int] = []
    for gain in channel_gain:
        previous = 0
        for i in range(RAMP_SIZE):
            x = i / (RAMP_SIZE - 1)
            x *= bri
            x = (x - 0.5) * con + 0.5
            x = min(1.0, max(0.0, x))
            x = x ** (1.0 / gam)
            if abs(sat - 1.0) > 1e-4:
                smooth = x * x * (3.0 - 2.0 * x)
                x = x + (smooth - x) * (sat - 1.0)
            x *= gain
            x = min(1.0, max(0.0, x))
            value = int(round(x * 65535))
            previous = max(previous, value)
            values.append(previous)
    return values


def _create_dc(monitor: Monitor) -> wintypes.HDC | None:
    return gdi32.CreateDCW(monitor.device_name, None, None, None) or None


def read_ramp(monitor: Monitor) -> list[int] | None:
    """Read the monitor's current ramp, so it can be restored later."""
    hdc = _create_dc(monitor)
    if not hdc:
        return None
    try:
        buf = _GammaRamp()
        if not gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(buf)):
            return None
        return [buf[channel][i] for channel in range(3) for i in range(RAMP_SIZE)]
    finally:
        gdi32.DeleteDC(hdc)


def write_ramp(monitor: Monitor, values: list[int]) -> bool:
    """Push a 768-entry ramp to one monitor. Returns False if the driver refuses it."""
    if len(values) != RAMP_SIZE * 3:
        raise ValueError("A gamma ramp needs exactly 768 entries")
    hdc = _create_dc(monitor)
    if not hdc:
        return False
    try:
        buf = _GammaRamp()
        for channel in range(3):
            base = channel * RAMP_SIZE
            for i in range(RAMP_SIZE):
                buf[channel][i] = min(65535, max(0, int(values[base + i])))
        return bool(gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(buf)))
    finally:
        gdi32.DeleteDC(hdc)


def foreground_exe() -> str | None:
    """Lower-case file name of the executable owning the foreground window."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name.lower()
    finally:
        kernel32.CloseHandle(handle)
    return None
