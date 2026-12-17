"""SQLiteデータベース接続および初期化モジュール。"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from flask import Flask, current_app, g

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_DB_PATH = str(BASE_DIR / "instance" / "timetable.db")


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """SQLite接続を生成し、Rowファクトリと外部キー制約を有効化する。"""
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> sqlite3.Connection:
    """現在のFlaskリクエストに紐づくSQLite接続を返す。"""
    if "db" not in g:
        db_path = current_app.config.get("DATABASE_PATH", DEFAULT_DB_PATH)
        g.db = get_db_connection(db_path)
    return g.db


def close_db(exception: Optional[BaseException] = None) -> None:
    """リクエスト終了時にSQLite接続をクローズする。"""
    _ = exception
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path: Optional[str] = None) -> None:
    """schema.sqlを実行してデータベーステーブルを初期化する。"""
    target_path = db_path or current_app.config.get("DATABASE_PATH", DEFAULT_DB_PATH)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_db_connection(target_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def init_app(app: Flask) -> None:
    """FlaskアプリケーションへDBティアダウン処理を登録する。"""
    app.teardown_appcontext(close_db)
