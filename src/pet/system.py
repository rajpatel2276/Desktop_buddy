import ctypes
import os
import sys
import winreg
from ctypes import wintypes

k32, u32, psapi = (ctypes.windll.kernel32, ctypes.windll.user32,
                   ctypes.windll.psapi)
k32.GetTickCount.restype = wintypes.DWORD
k32.GetCurrentProcess.restype = wintypes.HANDLE
k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
u32.GetForegroundWindow.restype = wintypes.HWND
u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

class _LII(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

class _SPS(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte),
                ("pct", ctypes.c_ubyte), ("res", ctypes.c_ubyte),
                ("life", wintypes.DWORD), ("full", wintypes.DWORD)]

def idle_seconds():
    """Seconds since the last mouse/keyboard input (no key contents read)."""
    lii = _LII()
    lii.cbSize = ctypes.sizeof(_LII)
    if not u32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((k32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0

def battery():
    """(percent, plugged_in) or None on desktops."""
    s = _SPS()
    if not k32.GetSystemPowerStatus(ctypes.byref(s)) or s.pct == 255:
        return None
    return s.pct, s.ac == 1

def trim_memory():
    try:
        psapi.EmptyWorkingSet(k32.GetCurrentProcess())
    except Exception:
        pass

def low_priority():
    try:
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)  # below normal
    except Exception:
        pass

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Buddy"

def _command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    py = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    py = py if os.path.exists(py) else sys.executable
    return f'"{py}" "{os.path.abspath(sys.argv[0])}"'

def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            winreg.QueryValueEx(k, NAME)
        return True
    except OSError:
        return False

def set_autostart(on):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0,
                            winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, _command())
            else:
                winreg.DeleteValue(k, NAME)
    except OSError:
        pass

def active_window_title():
    hwnd = u32.GetForegroundWindow()
    if not hwnd:
        return ""
    n = u32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value