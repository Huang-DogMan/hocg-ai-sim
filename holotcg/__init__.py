"""hololive OFFICIAL CARD GAME 規則引擎（日版總合規則 ver. 1.10.1）。"""

import os

# numpy 的矩陣運算預設開很多執行緒。對打和模擬都是很多個行程同時跑，每個行程再開一堆執行緒反而互相搶 CPU：
# 實測勝率模型算一次從 16 毫秒變成 233 毫秒。要在 numpy 載入前設定才有效。
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")


def _no_power_throttling() -> None:
    """Windows 11 會把沒有視窗的程式當成背景工作，降速並丟到小核（EcoQoS）：實測同樣 8 場對局慢 3 倍。
    這裡只要求不要對「這個行程」降速，不改系統設定；其他系統或舊版 Windows 就什麼都不做。"""
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):  # PROCESS_POWER_THROTTLING_STATE
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    s = State(1, 1, 0)  # EXECUTION_SPEED：自己控制，關掉降速
    k.SetProcessInformation(k.GetCurrentProcess(), 4, ctypes.byref(s), ctypes.sizeof(s))


if os.name == "nt":
    try:
        _no_power_throttling()
    except (OSError, AttributeError):
        pass
