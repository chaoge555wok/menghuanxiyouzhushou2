# -*- coding: utf-8 -*-
"""
梦幻西游跑商助手 —— 主程序（最终版）

交互流程：
1. 绑定梦幻窗口（按角色名隔离数据）
2. 框选「商品格子区」和「单价框」
3. 你在游戏里点商品 → 图标黄色高亮 → 软件自动认出商品 → 高亮软件里对应行
4. 你点那一行的左格或右格 → 软件抓当前单价框数字填入（左右含义界面标注）
5. 你点「记」→ 把左格价格存为买入价（可手动改）

安全：只读屏幕 + 本地识别，不读写内存、不 Hook、不模拟点击。
"""
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QTableWidget, QTableWidgetItem,
    QGroupBox, QMessageBox, QInputDialog, QFrame, QSizePolicy,
)

from config import Config
from database import TradeDB
from capture import WindowBinder, ScreenCapture, detect_highlight
from ocr import PriceOCR, TemplateMatcher

def _app_dir():
    """兼容两种运行方式：源码运行 / PyInstaller 打包后的 exe。
    打包后数据目录放到 exe 同目录的「跑商助手数据」文件夹，便于读写。"""
    if getattr(sys, "frozen", False):  # PyInstaller 打包后
        return Path(sys.executable).resolve().parent / "跑商助手数据"
    return Path(__file__).resolve().parent

APP_DIR = _app_dir()
PROFILES = APP_DIR / "profiles"
TEMPLATES = APP_DIR / "商品模板"


# ---------------------------------------------------------------- 后台检测线程
class WatchWorker(QThread):
    """定时检测黄色高亮 → 模板匹配认商品 → 发信号高亮对应行"""
    goods_detected = Signal(str)          # 商品名
    status = Signal(str)

    def __init__(self, cfg, binder, grabber, matcher):
        super().__init__()
        self.cfg, self.binder, self.grabber, self.matcher = cfg, binder, grabber, matcher
        self.running = True
        self.last_goods = None
        self.last_time = 0

    def stop(self):
        self.running = False

    def run(self):
        import time
        interval = self.cfg.get("check_interval_ms", 200) / 1000.0
        cooldown = self.cfg.get("recog_cooldown_ms", 800) / 1000.0
        while self.running:
            try:
                self._tick(cooldown)
            except Exception as e:
                self.status.emit(f"检测异常：{e}")
            self.msleep(int(interval * 1000))

    def _tick(self, cooldown):
        import time
        win = self.binder.bound
        if not win:
            self.status.emit("未绑定窗口")
            return
        self.binder.refresh_rect()
        grid_rect = self.cfg.get("regions", {}).get("goods_grid")
        if not grid_rect:
            self.status.emit("未框选商品格子区")
            return
        full = self.grabber.grab(win)
        if full is None:
            self.status.emit("抓屏失败")
            return
        grid = ScreenCapture.crop(full, grid_rect)
        hl = detect_highlight(grid)
        if not hl:
            return
        now = time.time()
        if now - self.last_time < cooldown:
            return
        self.last_time = now
        # 截取高亮格内部（去掉黄框边）做模板匹配
        x, y, w, h = hl
        icon = grid.crop((x + 2, y + 2, x + w - 2, y + h - 2))
        # 高亮可能出现在多个地点界面，遍历所有地点匹配
        goods = None
        loc = None
        for place in self.cfg.get("goods_by_location", {}).keys():
            goods = self.matcher.match(place, icon)
            if goods:
                loc = place
                break
        if goods:
            self.status.emit(f"已识别：{goods}（{loc}）")
            self.goods_detected.emit(goods)


# ---------------------------------------------------------------- 主窗口
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 先确定角色 → profile 目录
        boot_cfg = Config(PROFILES / "默认" / "config.json")
        role = boot_cfg.get("bound_role", "")
        self.profile = PROFILES / (role or "默认")
        self.profile.mkdir(parents=True, exist_ok=True)
        self.cfg = Config(self.profile / "config.json")
        self.db = TradeDB(self.profile / "data.db")

        self.binder = WindowBinder(self.cfg.get("window_title_keyword", "梦幻西游"))
        self.grabber = ScreenCapture(self.cfg.get("capture_mode", "screen"))
        self.ocr = PriceOCR(self.cfg.get("ocr_confidence", 0.5))
        self.matcher = TemplateMatcher(TEMPLATES, self.cfg.get("template_threshold", 0.8))
        self.worker = None
        self.folded = False
        self.highlight_goods = None

        self._build_ui()
        self._refresh_bind_label()
        self._refresh_tables()

    # ---------- UI ----------
    def _build_ui(self):
        self.setWindowTitle("跑商助手")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setMinimumSize(340, 220)
        self.resize(470, 600)

        root = QFrame()
        root.setStyleSheet("""
            QFrame{background:#f5f2ea;border:2px solid #b8863b;border-radius:8px}
            QLabel{color:#3a3328}
            QPushButton{background:#fff;border:1px solid #b8863b;border-radius:4px;color:#8a5f22;padding:4px 8px}
            QPushButton:hover{background:#f3e6cf}
            QComboBox{border:1px solid #d8cdb8;border-radius:4px;padding:3px}
            QTableWidget{background:#fff;gridline-color:#e6dfd2}
            QHeaderView::section{background:#efe4cd;color:#6b5837}
            QGroupBox{border:1px solid #d8cdb8;border-radius:5px;margin-top:7px;color:#8a5f22;font-weight:bold}
            QGroupBox::title{subcontrol-origin:margin;left:8px;padding:0 4px}
        """)
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)

        # 标题栏
        bar = QHBoxLayout()
        name = QLabel("🎯 跑商助手")
        name.setStyleSheet("font-weight:bold;color:#8a5f22;font-size:14px")
        name.mousePressEvent = self._drag_press
        name.mouseMoveEvent = self._drag_move
        bar.addWidget(name)
        bar.addStretch()
        bm = QPushButton("切换模式"); bm.clicked.connect(self.toggle_mode)
        bc = QPushButton("✕"); bc.setStyleSheet("color:#c0392b;border-color:#c0392b")
        bc.clicked.connect(self.close)
        bar.addWidget(bm); bar.addWidget(bc)
        lay.addLayout(bar)

        self.normal = QWidget(); self._build_normal(self.normal)
        lay.addWidget(self.normal)
        self.fold = QWidget(); self._build_fold(self.fold)
        lay.addWidget(self.fold); self.fold.hide()

        self.status_label = QLabel("未绑定窗口")
        self.status_label.setStyleSheet("color:#7a7163;font-size:11px")
        lay.addWidget(self.status_label)

    def _build_normal(self, parent):
        lay = QVBoxLayout(parent); lay.setContentsMargins(0,0,0,0); lay.setSpacing(6)

        # 绑定
        gb = QGroupBox("采集窗口"); h = QHBoxLayout(gb)
        self.bind_label = QLabel("未绑定"); self.bind_label.setStyleSheet("font-size:11px;color:#8a8275")
        h.addWidget(self.bind_label, 1)
        b = QPushButton("重新绑定"); b.clicked.connect(self.choose_window); h.addWidget(b)
        lay.addWidget(gb)

        # 路线
        gb = QGroupBox("跑商路线"); h = QHBoxLayout(gb)
        locs = list(self.cfg.get("goods_by_location", {}).keys())
        self.combo_l = QComboBox(); self.combo_l.addItems(locs)
        self.combo_r = QComboBox(); self.combo_r.addItems(locs)
        if len(locs) > 1: self.combo_r.setCurrentIndex(1)
        sw = QPushButton("⇄"); sw.clicked.connect(self.swap_route)
        h.addWidget(self.combo_l); h.addWidget(sw); h.addWidget(self.combo_r)
        self.combo_l.currentTextChanged.connect(self._refresh_tables)
        self.combo_r.currentTextChanged.connect(self._refresh_tables)
        lay.addWidget(gb)

        # 框选
        gb = QGroupBox("采集设置"); h = QHBoxLayout(gb)
        b1 = QPushButton("框选商品格子区"); b1.clicked.connect(lambda: self.hint_region("goods_grid"))
        b2 = QPushButton("框选单价框"); b2.clicked.connect(lambda: self.hint_region("price"))
        h.addWidget(b1); h.addWidget(b2)
        lay.addWidget(gb)

        # 两板块
        self.tbl = {}
        self.tm = {}
        pw = QWidget(); pl = QHBoxLayout(pw); pl.setSpacing(6)
        for side in ("l", "r"):
            box = QGroupBox(); vl = QVBoxLayout(box)
            tm = QLabel("刷新 --:--:--"); tm.setStyleSheet("font-size:9px;color:#8a8275")
            t = self._make_table()
            vl.addWidget(tm); vl.addWidget(t)
            pl.addWidget(box)
            self.tbl[side] = t; self.tm[side] = tm
        lay.addWidget(pw)

        # 买入记录
        gb = QGroupBox("我的买入记录"); vl = QVBoxLayout(gb)
        self.buy_tbl = QTableWidget(); self.buy_tbl.setColumnCount(3)
        self.buy_tbl.setHorizontalHeaderLabels(["商品", "买入价", "买入地"])
        self.buy_tbl.horizontalHeader().setStretchLastSection(True)
        vl.addWidget(self.buy_tbl)
        cb = QPushButton("清空买入记录"); cb.clicked.connect(self.clear_buy); vl.addWidget(cb)
        lay.addWidget(gb)

    def _build_fold(self, parent):
        lay = QVBoxLayout(parent); lay.setContentsMargins(0,0,0,0); lay.setSpacing(4)
        self.fold_tbl = {}
        self.fold_tm = {}
        pw = QWidget(); pl = QHBoxLayout(pw); pl.setSpacing(6)
        for side in ("l", "r"):
            box = QGroupBox(); vl = QVBoxLayout(box)
            tm = QLabel("--:--:--"); tm.setStyleSheet("font-size:9px;color:#8a5f22;font-weight:bold")
            t = self._make_table()
            vl.addWidget(tm); vl.addWidget(t)
            pl.addWidget(box)
            self.fold_tbl[side] = t; self.fold_tm[side] = tm
        lay.addWidget(pw)
        self.fold_buy = QLabel("买入：--"); self.fold_buy.setStyleSheet("font-size:11px;color:#6b5837")
        lay.addWidget(self.fold_buy)

    def _make_table(self):
        t = QTableWidget(); t.setColumnCount(3)
        t.setHorizontalHeaderLabels(["商品", "建议价", "当前价"])
        t.horizontalHeader().setStretchLastSection(True)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        t.cellClicked.connect(lambda row, col, tbl=t: self._on_click(tbl, row, col))
        t.cellDoubleClicked.connect(lambda row, col, tbl=t: self._on_double(tbl, row, col))
        return t

    def _table_side(self, tbl):
        return "l" if tbl is self.tbl.get("l") else "r"

    def _on_click(self, tbl, row, col):
        self._fill_price(tbl, row, col, use_shift=True)

    def _on_double(self, tbl, row, col):
        # 双击价格格 = 记买入价。价格由软件抓单价框采集，用户不用手动输入任何数字。
        if col != 2:
            return
        side = self._table_side(tbl)
        loc = self.combo_l.currentText() if side == "l" else self.combo_r.currentText()
        item = tbl.item(row, 0)
        if not item:
            return
        goods = item.text().replace(" ✓买", "").strip()
        price = self._grab_price()
        if price is None:
            return
        self.db.save_purchase(self._wid(), loc, goods, price)
        self._refresh_tables()

    def _grab_price(self):
        """抓游戏单价框的数字（当前价、买入价共用这个采集动作）"""
        win = self.binder.bound
        pr = self.cfg.get("regions", {}).get("price")
        if not win or not pr:
            QMessageBox.information(self, "提示", "请先绑定窗口并设置单价框坐标（config.json regions.price）")
            return None
        full = self.grabber.grab(win)
        price = self.ocr.recognize(ScreenCapture.crop(full, pr)) if full else None
        if price is None:
            QMessageBox.information(self, "识别失败", "没读到单价，检查单价框坐标或游戏界面")
        return price

    # ---------- 交互 ----------
    def _drag_press(self, e):
        self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
    def _drag_move(self, e):
        if e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
    def mousePressEvent(self, e):
        self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
    def mouseMoveEvent(self, e):
        if hasattr(self, "_drag_pos") and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def toggle_mode(self):
        self.folded = not self.folded
        self.normal.setVisible(not self.folded)
        self.fold.setVisible(self.folded)
        if self.folded:
            self.resize(430, 300)
        else:
            self.resize(470, 600)
        self._refresh_tables()

    def swap_route(self):
        a, b = self.combo_l.currentText(), self.combo_r.currentText()
        self.combo_l.setCurrentText(b); self.combo_r.setCurrentText(a)

    def choose_window(self):
        wins = self.binder.list_windows()
        if not wins:
            QMessageBox.information(self, "提示", "没找到游戏窗口，请先启动梦幻。"); return
        items = [w.title for w in wins]
        text, ok = QInputDialog.getItem(self, "选择游戏窗口", "绑定到：", items, 0, False)
        if not ok or not text:
            return
        w = wins[items.index(text)]
        self.binder.bind(w.hwnd)
        role = self.binder.extract_role()
        if role:
            self.cfg.set("bound_role", role)
            self.profile = PROFILES / role; self.profile.mkdir(parents=True, exist_ok=True)
            cfgpath = self.profile / "config.json"
            if not cfgpath.exists():
                import shutil
                shutil.copy(self.cfg.path, cfgpath)
            self.cfg = Config(cfgpath)
            self.db = TradeDB(self.profile / "data.db")
        self.bind_label.setText(f"已绑定：{w.title}")
        self.start_watch()

    def hint_region(self, which):
        name = "商品格子区" if which == "goods_grid" else "单价框"
        QMessageBox.information(self, "框选区域",
            f"请在游戏窗口里框出【{name}】的位置。\n"
            "原型阶段：请直接在 config.json 的 regions 里填坐标 [x,y,w,h]\n"
            "（相对绑定的梦幻窗口客户区，左上角为 0,0）")

    def clear_buy(self):
        self.db.clear_purchases(self._wid()); self._refresh_tables()

    def _wid(self):
        return self.cfg.get("bound_role") or "默认"

    # ---------- 数据回调 ----------
    def on_goods(self, name):
        self.highlight_goods = name
        self._refresh_tables()

    def on_status(self, s):
        self.status_label.setText(s)

    def _fill_price(self, tbl, row, col, use_shift=True):
        """单击价格格 → 抓单价框 → 填入。默认填左格，按住 Shift 填右格。"""
        if col != 2:
            return
        side = self._table_side(tbl)
        loc = self.combo_l.currentText() if side == "l" else self.combo_r.currentText()
        item = tbl.item(row, 0)
        if not item:
            return
        goods = item.text().replace(" ✓买", "").strip()
        price = self._grab_price()
        if price is None:
            return
        side_key = "right" if (QApplication.keyboardModifiers() & Qt.ShiftModifier) else "left"
        self.db.save_price(self._wid(), loc, goods, **{side_key: price})
        self._refresh_tables()

    def start_watch(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = WatchWorker(self.cfg, self.binder, self.grabber, self.matcher)
        self.worker.goods_detected.connect(self.on_goods)
        self.worker.status.connect(self.on_status)
        self.worker.start()

    # ---------- 表格 ----------
    def _fill_table(self, table, tm_label, loc, fold=False):
        goods_list = self.cfg.get_goods(loc)
        prices = self.db.get_prices(self._wid(), loc)
        last = self.db.get_last_update(self._wid(), loc)
        hhmm = last[-8:] if last else "--:--:--"
        tm_label.setText(hhmm)
        table.setRowCount(len(goods_list))
        lr = self.cfg.left_right(loc)
        for i, g in enumerate(goods_list):
            name, sug = g["name"], g["suggest"]
            rec = self.db.get_purchases(self._wid())
            bought = any(p[0] == name for p in rec)
            nm = QTableWidgetItem(name + (" ✓买" if bought else ""))
            if name == self.highlight_goods:
                nm.setBackground(Qt.yellow)
            table.setItem(i, 0, nm)
            table.setItem(i, 1, QTableWidgetItem(str(sug)))
            L, R, _ = prices.get(name, (None, None, None))
            cell = QTableWidgetItem(f"{L if L is not None else '--'} / {R if R is not None else '--'}")
            cell.setToolTip(f"左={lr[0]}  右={lr[1]}（点此格抓单价填入；按住Shift填右格）")
            table.setItem(i, 2, cell)
        # 列宽
        table.setColumnWidth(0, int(table.width()*0.34))
        table.setColumnWidth(1, int(table.width()*0.22))
        table.setColumnWidth(2, int(table.width()*0.42))

    def _refresh_tables(self):
        l, r = self.combo_l.currentText(), self.combo_r.currentText()
        self._fill_table(self.tbl["l"], self.tm["l"], l)
        self._fill_table(self.tbl["r"], self.tm["r"], r)
        self._fill_table(self.fold_tbl["l"], self.fold_tm["l"], l)
        self._fill_table(self.fold_tbl["r"], self.fold_tm["r"], r)
        # 买入记录
        rec = self.db.get_purchases(self._wid())
        self.buy_tbl.setRowCount(len(rec))
        for i, (goods, price, loc, tm) in enumerate(rec):
            self.buy_tbl.setItem(i, 0, QTableWidgetItem(goods))
            self.buy_tbl.setItem(i, 1, QTableWidgetItem(str(price)))
            self.buy_tbl.setItem(i, 2, QTableWidgetItem(loc))
        self.fold_buy.setText(f"买入：{rec[0][0]} {rec[0][1]}（{rec[0][2]}）" if rec else "买入：--")

    def closeEvent(self, e):
        if self.worker:
            self.worker.stop(); self.worker.wait(1000)
        super().closeEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
