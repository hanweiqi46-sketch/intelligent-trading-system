import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=True)

PROJECT_DIR = Path(__file__).resolve().parent.parent


def db_path() -> str:
    """返回账户库路径。测试可通过 ACCOUNTS_DB 指向临时库。"""
    return os.getenv("ACCOUNTS_DB") or str(PROJECT_DIR / "accounts.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def ensure_schema() -> None:
    """启动时确保数据库和所需的表都已经存在。"""
    with connect() as conn:
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE IF NOT EXISTS accounts (name TEXT PRIMARY KEY, account TEXT)")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                datetime DATETIME,
                type TEXT,
                message TEXT
            )
            """
        )
        conn.commit()


ensure_schema()


def write_account(name, account_dict):
    """把账户数据序列化成 JSON 后写入（或更新）accounts 表。"""
    json_data = json.dumps(account_dict)
    with connect() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO accounts (name, account)
            VALUES (?, ?)
            ON CONFLICT(name) DO UPDATE SET account=excluded.account
            """,
            (name.lower(), json_data),
        )
        conn.commit()


def read_account(name):
    """读取指定账户的数据；如果不存在则返回 None。"""
    with connect() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT account FROM accounts WHERE name = ?", (name.lower(),))
        row = cursor.fetchone()
        return json.loads(row[0]) if row else None


def write_log(name: str, type: str, message: str):
    """往 logs 表里写入一条日志记录。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO logs (name, datetime, type, message)
            VALUES (?, ?, ?, ?)
            """,
            (name.lower(), now, type, message),
        )
        conn.commit()


def read_log(name: str, last_n=10):
    """读取指定名字最近的若干条日志记录。"""
    last_n = max(1, min(int(last_n), 200))
    with connect() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT datetime, type, message FROM logs
            WHERE name = ?
            ORDER BY datetime DESC, id DESC
            LIMIT ?
            """,
            (name.lower(), last_n),
        )
        return reversed(cursor.fetchall())
