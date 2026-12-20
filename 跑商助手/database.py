# -*- coding: utf-8 -*-
"""
数据层：SQLite 存储。
- prices: 每个商品存两个价（左格价 left / 右格价 right），覆盖更新，只留最新
- purchases: 买入记录，新的覆盖旧的（同一商品只留一条）

多开：每条记录带 window_id（角色名），互不干扰。
"""
import sqlite3
from datetime import datetime


class TradeDB:
    def __init__(self, db_path="data.db"):
        self.db_path = str(db_path)
        self._init()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _init(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS prices (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    window_id  TEXT NOT NULL,
                    location   TEXT NOT NULL,
                    goods      TEXT NOT NULL,
                    left_price  INTEGER,
                    right_price INTEGER,
                    updated_at TEXT NOT NULL,
                    UNIQUE(window_id, location, goods)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    window_id  TEXT NOT NULL,
                    location   TEXT NOT NULL,
                    goods      TEXT NOT NULL,
                    price      INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(window_id, goods)
                )
            """)

    # ---------- 价格（覆盖更新） ----------
    def save_price(self, window_id, location, goods, left=None, right=None):
        """保存/更新价格。只传 left 就只更新左格，只传 right 就只更新右格。"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT left_price, right_price FROM prices "
                "WHERE window_id=? AND location=? AND goods=?",
                (window_id, location, goods)).fetchone()
            if row:
                nl = left if left is not None else row[0]
                nr = right if right is not None else row[1]
                conn.execute(
                    "UPDATE prices SET left_price=?, right_price=?, updated_at=? "
                    "WHERE window_id=? AND location=? AND goods=?",
                    (nl, nr, now, window_id, location, goods))
            else:
                conn.execute(
                    "INSERT INTO prices(window_id,location,goods,left_price,right_price,updated_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (window_id, location, goods, left, right, now))
        return now

    def get_prices(self, window_id, location):
        """返回 {goods: (left, right, updated_at)}"""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT goods, left_price, right_price, updated_at FROM prices "
                "WHERE window_id=? AND location=?", (window_id, location)).fetchall()
        return {r[0]: (r[1], r[2], r[3]) for r in rows}

    def get_last_update(self, window_id, location):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MAX(updated_at) FROM prices WHERE window_id=? AND location=?",
                (window_id, location)).fetchone()
        return row[0] if row else None

    # ---------- 买入记录（覆盖更新） ----------
    def save_purchase(self, window_id, location, goods, price):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO purchases(window_id,location,goods,price,updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(window_id,goods) DO UPDATE SET
                    location=excluded.location, price=excluded.price, updated_at=excluded.updated_at
            """, (window_id, location, goods, int(price), now))
        return now

    def get_purchases(self, window_id):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT goods, price, location, updated_at FROM purchases "
                "WHERE window_id=? ORDER BY updated_at DESC", (window_id,)).fetchall()
        return rows

    def clear_purchases(self, window_id):
        with self._connect() as conn:
            conn.execute("DELETE FROM purchases WHERE window_id=?", (window_id,))

    def clear_window(self, window_id):
        with self._connect() as conn:
            conn.execute("DELETE FROM prices WHERE window_id=?", (window_id,))
            conn.execute("DELETE FROM purchases WHERE window_id=?", (window_id,))


if __name__ == "__main__":
    import os, tempfile
    with tempfile.TemporaryDirectory() as d:
        db = TradeDB(os.path.join(d, "t.db"))
        db.save_price("号1", "地府", "纸钱", left=3100)
        db.save_price("号1", "地府", "纸钱", right=3200)  # 更新右格，左格保留
        db.save_price("号2", "地府", "纸钱", left=3300)  # 另一窗口独立
        print("号1 地府价:", db.get_prices("号1", "地府"))
        print("号2 地府价:", db.get_prices("号2", "地府"))
        db.save_purchase("号1", "地府", "纸钱", 3100)
        db.save_purchase("号1", "北俱芦洲", "纸钱", 3600)  # 覆盖旧的
        print("买入:", db.get_purchases("号1"))
    print("数据模块自测通过")
