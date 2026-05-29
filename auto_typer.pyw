"""
Auto Typer - 粘贴文本，倒计时后自动模拟键盘打字
支持中文、英文及所有 Unicode 字符的逐字输入
"""

import tkinter as tk
from tkinter import ttk
import ctypes
from ctypes import wintypes
import threading
import time
import sys

FONT = ("Microsoft YaHei", 11)

# ── Windows SendInput for Unicode keystrokes ──────────────────────────
# 必须定义所有 union 成员，确保 INPUT 结构体大小在 64 位系统上为 40 字节
# 否则 SendInput 直接返回 0，什么都不会发生

INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D

ULONG_PTR = wintypes.WPARAM  # pointer-sized unsigned int


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]


SendInput = ctypes.windll.user32.SendInput
SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
SendInput.restype = wintypes.UINT

# 启动时校验结构体大小，和系统不匹配直接报错
_expected_size = 40 if sys.maxsize > 2**32 else 28
assert ctypes.sizeof(INPUT) == _expected_size, (
    f"INPUT size mismatch: expected {_expected_size}, got {ctypes.sizeof(INPUT)}"
)


def _make_inputs(ch):
    """Return (keydown INPUT, keyup INPUT) for a single Unicode character."""
    down = INPUT(INPUT_KEYBOARD, INPUT_UNION())
    down.union.ki.wVk = 0
    down.union.ki.wScan = ord(ch)
    down.union.ki.dwFlags = KEYEVENTF_UNICODE
    down.union.ki.time = 0
    down.union.ki.dwExtraInfo = 0

    up = INPUT(INPUT_KEYBOARD, INPUT_UNION())
    up.union.ki.wVk = 0
    up.union.ki.wScan = ord(ch)
    up.union.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
    up.union.ki.time = 0
    up.union.ki.dwExtraInfo = 0

    return down, up


def _make_vk_input(vk):
    down = INPUT(INPUT_KEYBOARD, INPUT_UNION())
    down.union.ki.wVk = vk
    down.union.ki.wScan = 0
    down.union.ki.dwFlags = 0
    down.union.ki.time = 0
    down.union.ki.dwExtraInfo = 0

    up = INPUT(INPUT_KEYBOARD, INPUT_UNION())
    up.union.ki.wVk = vk
    up.union.ki.wScan = 0
    up.union.ki.dwFlags = KEYEVENTF_KEYUP
    up.union.ki.time = 0
    up.union.ki.dwExtraInfo = 0

    return down, up


def send_unicode_char(ch):
    """Send a single Unicode character as a keystroke. Raises OSError on failure."""
    down, up = _make_inputs(ch)
    n = SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    if n == 0:
        raise OSError("SendInput 失败 — 目标窗口可能需要以管理员身份运行本程序")
    SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def send_vk_key(vk):
    """Send a virtual-key keystroke (e.g. VK_RETURN for Enter)."""
    down, up = _make_vk_input(vk)
    n = SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    if n == 0:
        raise OSError("SendInput 失败 — 目标窗口可能需要以管理员身份运行本程序")
    SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def type_text(text, interval):
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == chr(13):
            send_vk_key(VK_RETURN)
            if i + 1 < len(text) and text[i + 1] == chr(10):
                i += 1
        elif ch == chr(10):
            send_vk_key(VK_RETURN)
        else:
            send_unicode_char(ch)
            if interval > 0:
                time.sleep(interval)
        i += 1


# ── GUI ────────────────────────────────────────────────────────────────


class AutoTyper:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("自动打字机")
        self.root.geometry("640x520")
        self.root.resizable(True, True)
        self.root.attributes("-topmost", True)

        self._build_ui()

    def _build_ui(self):
        bg = "#1e1e2e"
        fg = "#cdd6f4"
        surface = "#313244"

        top = ttk.Frame(self.root, padding=12)
        top.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            top,
            text="粘贴文本到下方输入框，设置参数后点击按钮，倒计时结束自动打字",
            font=FONT,
        ).pack(anchor=tk.W)

        self.text_area = tk.Text(
            top,
            font=("Microsoft YaHei", 12),
            wrap=tk.WORD,
            bg=surface,
            fg=fg,
            insertbackground=fg,
            relief=tk.FLAT,
            borderwidth=8,
            undo=True,
        )
        self.text_area.pack(fill=tk.BOTH, expand=True, pady=(8, 12))

        bottom = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        bottom.pack(fill=tk.X)

        # ── 第一行：速度 + 倒计时 ──
        row1 = ttk.Frame(bottom)
        row1.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(row1, text="打字速度 (秒/字):", font=FONT).pack(side=tk.LEFT)

        self.speed_var = tk.StringVar(value="0.08")
        speed_spin = ttk.Spinbox(
            row1,
            textvariable=self.speed_var,
            values=["0.02", "0.04", "0.06", "0.08", "0.10", "0.15", "0.20", "0.30"],
            width=6,
            font=FONT,
        )
        speed_spin.pack(side=tk.LEFT, padx=(4, 24))

        ttk.Label(row1, text="倒计时 (秒):", font=FONT).pack(side=tk.LEFT)

        self.countdown_var = tk.StringVar(value="3")
        countdown_spin = ttk.Spinbox(
            row1,
            textvariable=self.countdown_var,
            values=["1", "2", "3", "4", "5", "8", "10", "15", "20", "30"],
            width=6,
            font=FONT,
        )
        countdown_spin.pack(side=tk.LEFT, padx=4)

        # ── 第二行：状态 + 按钮 ──
        row2 = ttk.Frame(bottom)
        row2.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="就绪")
        self.status_label = ttk.Label(
            row2,
            textvariable=self.status_var,
            font=FONT,
            foreground="#89b4fa",
        )
        self.status_label.pack(side=tk.LEFT, padx=8)

        self.btn = ttk.Button(
            row2,
            text="开始打字",
            command=self.start_typing,
        )
        self.btn.pack(side=tk.RIGHT)

    def start_typing(self):
        text = self.text_area.get("1.0", "end-1c")
        if not text.strip():
            self.status_var.set("请先输入文本！")
            return

        try:
            countdown = int(self.countdown_var.get())
        except ValueError:
            countdown = 3

        self.btn.config(state="disabled")
        self.text_area.config(state="disabled")
        self._countdown(countdown)

    def _countdown(self, n):
        if n > 0:
            self.status_var.set(f"倒计时 {n} 秒 — 请切换到目标窗口")
            self.root.after(1000, lambda: self._countdown(n - 1))
        else:
            self.status_var.set("正在打字中，请勿操作...")
            text = self.text_area.get("1.0", "end-1c")
            try:
                interval = max(0.005, float(self.speed_var.get()))
            except ValueError:
                interval = 0.08
            threading.Thread(
                target=self._do_type, args=(text, interval), daemon=True
            ).start()

    def _do_type(self, text, interval):
        try:
            type_text(text, interval)
        except OSError as e:
            self.root.after(0, lambda: self.status_var.set(str(e)))
            self.root.after(0, self._reset)
            return
        except Exception as e:
            self.root.after(0, lambda: self.status_var.set(f"出错: {e}"))
            self.root.after(0, self._reset)
            return
        self.root.after(0, self._done)

    def _done(self):
        self.status_var.set("打字完成！")
        self._reset()

    def _reset(self):
        self.btn.config(state="normal")
        self.text_area.config(state="normal")


if __name__ == "__main__":
    app = AutoTyper()
    app.root.mainloop()
