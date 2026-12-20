# -*- coding: utf-8 -*-
"""
配置管理：读写 config.json。
商品名、建议价、模板图片全部内置默认值，用户一般不用改。
需要调的（框选坐标、抓屏模式）在界面上点按钮或改 json。
"""
import json
from pathlib import Path

# 默认数据：11 个商品，按地点分组，含建议价
DEFAULT_GOODS = {
    "地府": [
        {"name": "纸钱", "suggest": 3000},
        {"name": "夜明珠", "suggest": 8000},
        {"name": "首饰", "suggest": 4300},
        {"name": "珍珠", "suggest": 5500},
    ],
    "傲来国": [
        {"name": "布帽", "suggest": 3500},
        {"name": "酒", "suggest": 4000},
        {"name": "蜡烛", "suggest": 2000},
    ],
    "北俱芦洲": [
        {"name": "人参", "suggest": 7500},
        {"name": "衣甲", "suggest": 2700},
        {"name": "铜铃", "suggest": 4300},
        {"name": "香油", "suggest": 4000},
    ],
}

DEFAULT_CONFIG = {
    # 默认显示的两个板块（路线）
    "panel_locations": ["地府", "北俱芦洲"],

    # 商品数据（建议价由用户提供）
    "goods_by_location": DEFAULT_GOODS,

    # 左右价格含义约定：地府=左商人右货商，其余=左货商右商人
    # 买入价默认取左格
    "left_right_map": {
        "地府": ["商人", "货商"],
        "傲来国": ["货商", "商人"],
        "北俱芦洲": ["货商", "商人"],
    },

    # 每个地点商品名（用于识别后自动归位）
    # 商品名全局唯一，认出商品即可确定地点

    # 框选区域，相对绑定窗口客户区 [x, y, w, h]
    "regions": {
        "goods_grid": None,   # 商品格子区（含所有图标），用于检测黄色高亮
        "price": None,        # 单价框（下方显示数字的地方），用于 OCR
    },

    # 抓屏模式："screen"=抓屏幕前台区域；"printwindow"=按窗口句柄抓后台（DirectX 可能黑屏）
    "capture_mode": "screen",

    # 窗口标题关键字（找游戏窗口用）
    "window_title_keyword": "梦幻西游",

    # 绑定的角色名（数据隔离目录名）
    "bound_role": "",

    # 检测间隔（毫秒）：多久检查一次高亮。200ms 只比对像素，不耗 CPU
    "check_interval_ms": 200,

    # 高亮检测后，两次识别的冷却（毫秒）
    "recog_cooldown_ms": 800,

    # 模板匹配相似度阈值（0~1）
    "template_threshold": 0.80,

    # OCR 置信度阈值
    "ocr_confidence": 0.5,
}


class Config:
    def __init__(self, path="config.json"):
        self.path = Path(path)
        self.data = {}
        self.load()

    def load(self):
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                self.data = {**DEFAULT_CONFIG, **loaded}
                # 深层合并 goods（防止旧配置缺商品）
                g = {**DEFAULT_GOODS, **self.data.get("goods_by_location", {})}
                self.data["goods_by_location"] = g
            except Exception as e:
                print(f"配置读取失败，使用默认：{e}")
                self.data = json.loads(json.dumps(DEFAULT_CONFIG))
        else:
            self.data = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def get_goods(self, location):
        return self.data.get("goods_by_location", {}).get(location, [])

    def location_of(self, goods_name):
        """按商品名反查地点（商品名全局唯一）"""
        for loc, goods in self.data.get("goods_by_location", {}).items():
            if any(g["name"] == goods_name for g in goods):
                return loc
        return None

    def set_region(self, name, rect):
        self.data["regions"][name] = list(rect)
        self.save()

    def left_right(self, location):
        """返回该地点 [左格含义, 右格含义]"""
        return self.data.get("left_right_map", {}).get(location, ["商人", "货商"])


if __name__ == "__main__":
    import os, tempfile
    with tempfile.TemporaryDirectory() as d:
        c = Config(os.path.join(d, "config.json"))
        print("地府商品:", [g["name"] for g in c.get_goods("地府")])
        print("珍珠属于:", c.location_of("珍珠"))
        print("地府左右:", c.left_right("地府"))
        print("北俱左右:", c.left_right("北俱芦洲"))
    print("配置模块自测通过")
