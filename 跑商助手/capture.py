# -*- coding: utf-8 -*-
"""
抓屏 + 窗口绑定 + 黄色高亮格检测。

安全说明：
- 只用 Windows 系统公开 API（EnumWindows / GetWindowRect / PrintWindow / GDI BitBlt）
- 不读写游戏内存、不 Hook、不模拟点击、不发任何输入给游戏
- 等价于"用眼睛看屏幕"，游戏无法感知

抓屏两种模式：
- screen：抓屏幕区域（游戏窗口须在前台可见，置顶面板别盖住框选区）
- printwindow：按窗口句柄抓后台（能抓被遮挡窗口，但 DirectX 可能黑屏，需实测）
"""
import hashlib
import numpy as np
from PIL import Image


class WindowInfo:
    def __init__(self, hwnd, title, rect):
        self.hwnd = hwnd
        self.title = title
        self.rect = rect  # (left, top, right, bottom)

    def __repr__(self):
        return f"WindowInfo({self.hwnd}, {self.title!r}, {self.rect})"


class WindowBinder:
    def __init__(self, keyword="梦幻西游"):
        self.keyword = keyword
        self.bound = None

    def list_windows(self):
        import win32gui
        out = []
        def enum(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd)
            if self.keyword and self.keyword in title:
                out.append(WindowInfo(hwnd, title, win32gui.GetWindowRect(hwnd)))
        win32gui.EnumWindows(enum, None)
        return out

    def bind(self, hwnd):
        import win32gui
        self.bound = WindowInfo(hwnd, win32gui.GetWindowText(hwnd),
                                win32gui.GetWindowRect(hwnd))
        return self.bound

    def refresh_rect(self):
        import win32gui
        if self.bound and win32gui.IsWindow(self.bound.hwnd):
            self.bound.rect = win32gui.GetWindowRect(self.bound.hwnd)
        return self.bound.rect if self.bound else None

    def extract_role(self):
        """从窗口标题提取角色名，作为数据隔离目录名"""
        if not self.bound:
            return ""
        t = self.bound.title
        for sep in [" - ", "－", "-", "—"]:
            if sep in t:
                parts = [p.strip() for p in t.split(sep) if p.strip()]
                parts = [p for p in parts if self.keyword not in p]
                if parts:
                    return parts[-1]
        return t.strip()


class ScreenCapture:
    def __init__(self, mode="screen"):
        self.mode = mode

    def grab(self, win_info):
        if self.mode == "printwindow":
            return self._grab_pw(win_info)
        return self._grab_screen(win_info)

    def _grab_screen(self, win_info):
        import pyautogui
        l, t, r, b = win_info.rect
        w, h = r - l, b - t
        if w <= 0 or h <= 0:
            return None
        return pyautogui.screenshot(region=(l, t, w, h))

    def _grab_pw(self, win_info):
        import win32gui, win32ui, win32con
        l, t, r, b = win_info.rect
        w, h = r - l, b - t
        if w <= 0 or h <= 0:
            return None
        hwnd = win_info.hwnd
        hdc = win32gui.GetWindowDC(hwnd)
        mfc = win32ui.CreateDCFromHandle(hdc)
        save = mfc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(mfc, w, h)
        save.SelectObject(bmp)
        res = win32gui.PrintWindow(hwnd, save.GetSafeHdc(), 2)  # PW_RENDERFULLCONTENT
        if res != 1:
            save.BitBlt((0, 0), (w, h), mfc, (0, 0), win32con.SRCCOPY)
        info = bmp.GetInfo()
        data = bmp.GetBitmapBits(True)
        img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                               data, "raw", "BGRX", 0, 1)
        win32gui.DeleteObject(bmp.GetHandle())
        save.DeleteDC(); mfc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)
        return img

    @staticmethod
    def crop(img, rect):
        if img is None or rect is None:
            return None
        x, y, w, h = rect
        return img.crop((x, y, x + w, y + h))

    @staticmethod
    def hash_img(img):
        if img is None:
            return None
        return hashlib.md5(np.asarray(img.convert("L")).tobytes()).hexdigest()


def detect_highlight(grid_img, min_yellow=40):
    """
    在商品格子区截图里检测黄色高亮格，返回高亮区域 [x,y,w,h]（相对 grid_img）。
    黄色高亮是梦幻选中商品的标志。 HSV: H≈20-35(OpenCV 0-180), S高, V高。
    找不到返回 None。
    """
    if grid_img is None:
        return None
    import cv2
    arr = np.array(grid_img.convert("RGB"))[:, :, ::-1]  # BGR
    hsv = cv2.cvtColor(arr, cv2.COLOR_BGR2HSV)
    # 黄色掩码
    mask = cv2.inRange(hsv, np.array([18, 90, 120]), np.array([40, 255, 255]))
    cnt = int(np.count_nonzero(mask) / 255)
    if cnt < min_yellow:
        return None
    # 找黄色像素的外接矩形
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return None
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    # 过滤掉太大的区域（可能整个界面误判）
    H, W = mask.shape
    if (x1 - x0) > W * 0.6 or (y1 - y0) > H * 0.6:
        return None
    return [x0, y0, x1 - x0 + 1, y1 - y0 + 1]


if __name__ == "__main__":
    from PIL import Image
    # 纯逻辑自测：造一张带黄框的图，应能检出
    img = Image.new("RGB", (200, 100), "gray")
    for x in range(50, 90):
        for y in range(20, 24):
            img.putpixel((x, y), (255, 220, 40))
    print("检出黄框:", detect_highlight(img))
    plain = Image.new("RGB", (200, 100), "gray")
    print("无黄框:", detect_highlight(plain))
    print("抓屏模块自测通过（Windows API 部分需实测）")
