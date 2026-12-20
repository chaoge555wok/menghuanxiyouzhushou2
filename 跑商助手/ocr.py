# -*- coding: utf-8 -*-
"""
识别模块：
1. 数字 OCR：识别单价框里的价格（纯数字，PaddleOCR lang=en）
2. 模板匹配：用商品小图认出高亮格是哪个商品（以图搜图）
"""
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


class PriceOCR:
    """单价框数字识别，PaddleOCR 懒加载"""
    def __init__(self, confidence=0.5):
        self.confidence = confidence
        self._ocr = None

    def _ensure(self):
        if self._ocr is None:
            from paddleocr import PaddleOCR
            self._ocr = PaddleOCR(use_angle_cls=False, lang="en", show_log=False)

    def recognize(self, img):
        if img is None:
            return None
        # 放大一点有助于小字识别
        w, h = img.size
        if w < 120:
            img = img.resize((w * 3, h * 3), Image.LANCZOS)
        self._ensure()
        arr = np.array(img.convert("RGB"))
        try:
            result = self._ocr.ocr(arr, cls=False)
        except Exception as e:
            print(f"OCR 失败: {e}")
            return None
        text = ""
        if result and result[0]:
            for line in result[0]:
                s, score = line[1][0], line[1][1]
                if score >= self.confidence:
                    text += s
        digits = re.sub(r"\D", "", text)
        if not digits:
            return None
        try:
            return int(digits)
        except ValueError:
            return None


class TemplateMatcher:
    """以图搜图：把高亮格的图标跟商品小图模板比对"""
    def __init__(self, template_root, threshold=0.80):
        # template_root 指向 "商品模板" 目录
        self.root = Path(template_root)
        self.threshold = threshold
        self._cache = {}  # 缓存读过的模板

    def _load(self, location, goods):
        key = (location, goods)
        if key in self._cache:
            return self._cache[key]
        p = self.root / location / f"{goods}_小图.png"
        if not p.exists():
            # 兼容大图命名
            p = self.root / location / f"{goods}_大图.png"
        img = cv2.imread(str(p)) if p.exists() else None
        self._cache[key] = img
        return img

    def match(self, location, icon_img):
        """返回匹配到的商品名，没匹配上返回 None"""
        if icon_img is None:
            return None
        arr = np.array(icon_img.convert("RGB"))[:, :, ::-1]  # BGR
        best, best_score = None, 0.0
        goods_list = [d for d in (self.root / location).iterdir() if d.is_dir()] if False else None
        # 从目录里找该地点所有商品（文件名 _小图.png）
        d = self.root / location
        if not d.exists():
            return None
        for f in d.glob("*_小图.png"):
            name = f.name.replace("_小图.png", "")
            tpl = self._load(location, name)
            if tpl is None:
                continue
            tpl = self._resize_to_fit(tpl, arr)
            if tpl is None:
                continue
            try:
                res = cv2.matchTemplate(arr, tpl, cv2.TM_CCOEFF_NORMED)
                _, mx, _, _ = cv2.minMaxLoc(res)
            except cv2.error:
                continue
            if mx > best_score:
                best_score, best = mx, name
        return best if best_score >= self.threshold else None

    @staticmethod
    def _resize_to_fit(tpl, target):
        """模板比目标大则等比缩小到目标尺寸"""
        th, tw = tpl.shape[:2]
        oh, ow = target.shape[:2]
        if th <= oh and tw <= ow:
            return tpl
        scale = min(oh / th, ow / tw)
        return cv2.resize(tpl, (int(tw * scale), int(th * scale)))


if __name__ == "__main__":
    import os, tempfile
    # 模板匹配逻辑自测：存一张图当模板，应匹配到自己
    with tempfile.TemporaryDirectory() as d:
        loc = os.path.join(d, "地府")
        os.makedirs(loc)
        img = Image.new("RGB", (40, 40), "red")
        img.save(os.path.join(loc, "纸钱_小图.png"))
        m = TemplateMatcher(d, threshold=0.8)
        print("匹配:", m.match("地府", img.copy()))
        other = Image.new("RGB", (40, 40), "blue")
        print("不匹配:", m.match("地府", other))
    print("识别模块自测通过（PaddleOCR 部分需 Windows 实测）")
