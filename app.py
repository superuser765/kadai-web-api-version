"""時間割・課題・持ち物管理 Web API サーバー（Flask + SQLite）。"""

from __future__ import annotations

import hmac
import os
import re
import secrets
import sqlite3
import time
from datetime import date, timedelta
from functools import wraps
from typing import Any, Callable, Optional

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    g,
    jsonify,
    render_template,
    request,
    session,
)
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import database

load_dotenv()

DAYS = ("月", "火", "水", "木", "金", "土")
SEMESTERS = ("前期", "後期")
DOMAIN_REGEX = re.compile(r"^[^@\s]+@chibatech\.ac\.jp$", re.IGNORECASE)
DEADLINE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_REGEX = re.compile(r"^\d{2}:\d{2}$")
SCHEDULE_KEY_REGEX = re.compile(r"^(\d+):(\d{4}-\d{2}-\d{2}):(\d{1,2}):(\d{2}:\d{2})$")

DEFAULT_LECTURES = (
    ("月", 1, "情報工学"),
    ("月", 3, "プログラミング"),
    ("火", 2, "情報倫理"),
    ("水", 1, "データベース"),
    ("水", 3, "数学"),
    ("木", 2, "ネットワーク"),
    ("金", 1, "英語"),
    ("金", 3, "Web制作"),
)

MAX_EMAIL_LEN = 255
MAX_PASSWORD_LEN = 256
MIN_PASSWORD_LEN = 12
MAX_TITLE_LEN = 100
MAX_MEMO_LEN = 1000

DAY_ORDER_SQL = (
    "CASE day "
    "WHEN '月' THEN 0 WHEN '火' THEN 1 WHEN '水' THEN 2 "
    "WHEN '木' THEN 3 WHEN '金' THEN 4 WHEN '土' THEN 5 ELSE 9 END"
)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def api_error(
    status: int,
    code: str,
    message: str,
    details: Optional[dict[str, str]] = None,
) -> tuple[Response, int]:
    """仕様書準拠の統一エラーJSONレスポンスを生成する。"""
    payload: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
        }
    }
    if details:
        payload["error"]["details"] = details
    return jsonify(payload), status


def serialize_user(row: sqlite3.Row) -> dict[str, Any]:
    """ユーザーレコードをAPI返却形式へ変換する（パスワード情報は含めない）。"""
    return {
        "id": row["id"],
        "email": row["email"],
        "currentSemester": row["current_semester"],
    }


def serialize_assignment(row: sqlite3.Row, include_semester: bool = True) -> dict[str, Any]:
    """課題レコードをAPI返却形式へ変換する。"""
    data: dict[str, Any] = {
        "id": row["id"],
        "day": row["day"],
        "period": row["period"],
        "lectureName": row["lecture_name"],
        "title": row["title"],
        "deadline": row["deadline"],
        "isCompleted": bool(row["is_completed"]),
        "memo": row["memo"],
    }
    if include_semester:
        data = {
            "id": row["id"],
            "semester": row["semester"],
            **{k: v for k, v in data.items() if k != "id"},
        }
    return data


def serialize_item(row: sqlite3.Row, include_semester: bool = True) -> dict[str, Any]:
    """持ち物レコードをAPI返却形式へ変換する。"""
    data: dict[str, Any] = {
        "id": row["id"],
        "day": row["day"],
        "period": row["period"],
        "lectureName": row["lecture_name"],
        "title": row["title"],
        "checked": bool(row["checked"]),
    }
    if include_semester:
        data = {
            "id": row["id"],
            "semester": row["semester"],
            **{k: v for k, v in data.items() if k != "id"},
        }
    return data


def ensure_csrf_token() -> str:
    """セッションに紐づくCSRFトークンを取得または新規生成する。"""
    token = session.get("csrf_token")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def _is_same_origin() -> bool:
    """OriginまたはRefererヘッダーが存在する場合、同一オリジンかを検証する。"""
    origin = request.headers.get("Origin")
    if origin:
        expected_scheme_host = request.host_url.rstrip("/")
        return origin.rstrip("/") == expected_scheme_host
    referer = request.headers.get("Referer")
    if referer:
        expected_prefix = request.host_url.rstrip("/") + "/"
        return referer.startswith(expected_prefix) or referer.rstrip("/") == request.host_url.rstrip("/")
    return True


def _validate_csrf() -> Optional[tuple[Response, int]]:
    """状態変更リクエストのオリジンおよびX-CSRF-Tokenヘッダーを検証する。"""
    if not _is_same_origin():
        return api_error(403, "CSRF_ERROR", "不正な送信元からのリクエストです。")
    expected = session.get("csrf_token")
    provided = request.headers.get("X-CSRF-Token", "")
    if not isinstance(expected, str) or not expected or not provided:
        return api_error(403, "CSRF_ERROR", "CSRFトークンが不足しています。")
    if not hmac.compare_digest(expected, provided):
        return api_error(403, "CSRF_ERROR", "CSRFトークンが無効です。")
    return None


def _get_json_body() -> tuple[Optional[dict[str, Any]], Optional[tuple[Response, int]]]:
    """リクエストボディをJSONオブジェクトとして解析する。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, api_error(400, "VALIDATION_ERROR", "JSONオブジェクト形式で送信してください。")
    return data, None


def _is_valid_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_semester(value: Any) -> Optional[str]:
    if isinstance(value, str) and value in SEMESTERS:
        return value
    return None


def _validate_day(value: Any) -> Optional[str]:
    if isinstance(value, str) and value in DAYS:
        return value
    return None


def _validate_period(value: Any) -> Optional[int]:
    if _is_valid_int(value) and 1 <= value <= 10:
        return value
    return None


def _validate_deadline(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not DEADLINE_REGEX.match(value):
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        return None
    return value


def _validate_notify_time(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not TIME_REGEX.match(value):
        return None
    hour, minute = map(int, value.split(":"))
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return value
    return None


def _validate_text(value: Any, max_len: int = MAX_TITLE_LEN) -> Optional[str]:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not trimmed or len(trimmed) > max_len:
        return None
    return trimmed


def _parse_positive_int(raw: str) -> Optional[int]:
    if not raw.isdigit():
        return None
    num = int(raw)
    return num if num > 0 else None


def _resolve_semester_param(user_row: sqlite3.Row) -> tuple[Optional[str], Optional[tuple[Response, int]]]:
    semester_param = request.args.get("semester")
    if semester_param is None:
        return user_row["current_semester"], None
    semester = _validate_semester(semester_param)
    if not semester:
        return None, api_error(
            400,
            "VALIDATION_ERROR",
            "学期は「前期」または「後期」を指定してください。",
            {"semester": "前期 または 後期 を指定してください。"},
        )
    return semester, None


def _resolve_day_period_filters() -> tuple[Optional[str], Optional[int], Optional[tuple[Response, int]]]:
    day_param = request.args.get("day")
    period_param = request.args.get("period")

    day: Optional[str] = None
    if day_param is not None:
        day = _validate_day(day_param)
        if not day:
            return None, None, api_error(
                400,
                "VALIDATION_ERROR",
                "曜日の指定が不正です。",
                {"day": "月〜土 のいずれかを指定してください。"},
            )

    period: Optional[int] = None
    if period_param is not None:
        parsed = _parse_positive_int(period_param)
        if parsed is None or parsed > 10:
            return None, None, api_error(
                400,
                "VALIDATION_ERROR",
                "時限の指定が不正です。",
                {"period": "1〜10の整数を指定してください。"},
            )
        period = parsed

    return day, period, None


def _get_current_user() -> Optional[sqlite3.Row]:
    user_id = session.get("user_id")
    if not _is_valid_int(user_id):
        return None
    db = database.get_db()
    user = db.execute(
        "SELECT id, email, current_semester FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        return None
    return user


def require_auth(require_csrf: bool = False) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """認証（および必要に応じてCSRFトークン）を要求するデコレータ。"""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _get_current_user()
            if user is None:
                return api_error(401, "UNAUTHORIZED", "セッションが無効または期限切れです。")
            if require_csrf:
                csrf_err = _validate_csrf()
                if csrf_err is not None:
                    return csrf_err
            g.current_user = user
            return func(*args, **kwargs)

        return wrapper

    return decorator


def _get_notification_settings_payload(db: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    """指定ユーザーの通知設定および通知済み履歴を取得する。"""
    settings = db.execute(
        "SELECT deadline_notice, lecture_notice, days_before, notify_time "
        "FROM notification_settings WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if settings is None:
        db.execute(
            "INSERT INTO notification_settings (user_id, deadline_notice, lecture_notice, days_before, notify_time) "
            "VALUES (?, 1, 0, 1, '09:00')",
            (user_id,),
        )
        db.commit()
        settings = db.execute(
            "SELECT deadline_notice, lecture_notice, days_before, notify_time "
            "FROM notification_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()

    logs = db.execute(
        "SELECT schedule_key, notified_at FROM notification_logs WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    notified_keys = {row["schedule_key"]: row["notified_at"] for row in logs}

    return {
        "deadlineNotice": bool(settings["deadline_notice"]),
        "lectureNotice": bool(settings["lecture_notice"]),
        "daysBefore": settings["days_before"],
        "notifyTime": settings["notify_time"],
        "notifiedKeys": notified_keys,
    }


def _fetch_assignment_row(db: sqlite3.Connection, assignment_id: int) -> Optional[sqlite3.Row]:
    return db.execute(
        "SELECT a.id, a.user_id, a.semester, a.day, a.period, a.title, a.deadline, "
        "a.is_completed, a.memo, COALESCE(l.name, '授業名未設定') AS lecture_name "
        "FROM assignments a "
        "LEFT JOIN lectures l ON l.user_id = a.user_id AND l.semester = a.semester "
        "AND l.day = a.day AND l.period = a.period "
        "WHERE a.id = ?",
        (assignment_id,),
    ).fetchone()


def _fetch_item_row(db: sqlite3.Connection, item_id: int) -> Optional[sqlite3.Row]:
    return db.execute(
        "SELECT i.id, i.user_id, i.semester, i.day, i.period, i.title, i.checked, "
        "COALESCE(l.name, '授業名未設定') AS lecture_name "
        "FROM items i "
        "LEFT JOIN lectures l ON l.user_id = i.user_id AND l.semester = i.semester "
        "AND l.day = i.day AND l.period = i.period "
        "WHERE i.id = ?",
        (item_id,),
    ).fetchone()


def create_app(test_config: Optional[dict[str, Any]] = None) -> Flask:
    """Flaskアプリケーションを生成して設定・ルートを登録する。"""
    app = Flask(__name__, template_folder="templates", static_folder="static")

    flask_env = os.environ.get("FLASK_ENV", "development").strip().lower()
    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if test_config and "SECRET_KEY" in test_config:
        secret_key = str(test_config["SECRET_KEY"])

    if not secret_key or secret_key == "replace-with-a-long-random-secret-key":
        if flask_env == "production" and not (test_config and test_config.get("TESTING")):
            raise RuntimeError(
                "本番環境では環境変数 SECRET_KEY に安全なランダム値を設定する必要があります。"
            )
        secret_key = secrets.token_hex(32)

    db_path = os.environ.get("DATABASE_PATH", database.DEFAULT_DB_PATH)
    app.config.from_mapping(
        SECRET_KEY=secret_key,
        DATABASE_PATH=db_path,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_env_bool("SESSION_COOKIE_SECURE", False),
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        JSON_AS_ASCII=False,
    )

    if test_config is not None:
        app.config.update(test_config)

    database.init_app(app)
    with app.app_context():
        database.init_db(app.config["DATABASE_PATH"])

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'self'",
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException) -> Any:
        if request.path.startswith("/api/"):
            code_map = {
                400: "VALIDATION_ERROR",
                401: "UNAUTHORIZED",
                403: "FORBIDDEN",
                404: "NOT_FOUND",
                405: "METHOD_NOT_ALLOWED",
                409: "CONFLICT",
                422: "UNPROCESSABLE_ENTITY",
            }
            return api_error(
                err.code or 500,
                code_map.get(err.code or 500, "HTTP_ERROR"),
                err.description or "リクエストを処理できませんでした。",
            )
        return err

    @app.errorhandler(Exception)
    def handle_unexpected_exception(err: Exception) -> Any:
        app.logger.exception("Unhandled server error: %s", err)
        if request.path.startswith("/api/"):
            return api_error(500, "INTERNAL_SERVER_ERROR", "サーバー内部エラーが発生しました。")
        return "サーバー内部エラーが発生しました。", 500

    # --- 画面配信 ---

    @app.get("/")
    def index() -> str:
        csrf_token = ensure_csrf_token()
        return render_template("index.html", csrf_token=csrf_token)

    # --- 認証・セッション API ---

    @app.get("/api/auth/csrf-token")
    def get_csrf_token() -> tuple[Response, int]:
        token = ensure_csrf_token()
        return jsonify({"csrfToken": token}), 200

    @app.post("/api/auth/register")
    def register() -> tuple[Response, int]:
        if not _is_same_origin():
            return api_error(403, "CSRF_ERROR", "不正な送信元からのリクエストです。")

        body, err = _get_json_body()
        if err:
            return err

        raw_email = body.get("email")
        password = body.get("password")
        password_confirm = body.get("passwordConfirm")

        if not isinstance(raw_email, str):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "大学メール（@chibatech.ac.jp）のみ登録できます。",
                {"email": "メールアドレスを入力してください。"},
            )
        email = raw_email.strip().lower()
        if not email or len(email) > MAX_EMAIL_LEN or not DOMAIN_REGEX.match(email):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "大学メール（@chibatech.ac.jp）のみ登録できます。",
                {"email": "@chibatech.ac.jp のメールアドレスを指定してください。"},
            )

        if not isinstance(password, str) or len(password) < MIN_PASSWORD_LEN:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "パスワードは12文字以上にしてください。",
                {"password": "12文字以上の文字列を指定してください。"},
            )
        if len(password) > MAX_PASSWORD_LEN:
            return api_error(
                400,
                "VALIDATION_ERROR",
                f"パスワードは{MAX_PASSWORD_LEN}文字以内にしてください。",
                {"password": f"{MAX_PASSWORD_LEN}文字以内で指定してください。"},
            )

        if not isinstance(password_confirm, str) or password != password_confirm:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "パスワードが一致しません。",
                {"passwordConfirm": "パスワードと一致させてください。"},
            )

        db = database.get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing is not None:
            return api_error(
                409,
                "ACCOUNT_ALREADY_EXISTS",
                "このアカウントはすでに登録されています。",
            )

        password_hash = generate_password_hash(password)
        try:
            cursor = db.execute(
                "INSERT INTO users (email, password_hash, current_semester) VALUES (?, ?, '後期')",
                (email, password_hash),
            )
            user_id = cursor.lastrowid
            db.executemany(
                "INSERT INTO lectures (user_id, semester, day, period, name) VALUES (?, '後期', ?, ?, ?)",
                [(user_id, day, period, name) for day, period, name in DEFAULT_LECTURES],
            )
            db.execute(
                "INSERT INTO notification_settings (user_id, deadline_notice, lecture_notice, days_before, notify_time) "
                "VALUES (?, 1, 0, 1, '09:00')",
                (user_id,),
            )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            return api_error(
                409,
                "ACCOUNT_ALREADY_EXISTS",
                "このアカウントはすでに登録されています。",
            )

        user_row = db.execute(
            "SELECT id, email, current_semester FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return jsonify({
            "message": "登録しました。ログインしてください。",
            "user": serialize_user(user_row),
        }), 201

    @app.post("/api/auth/login")
    def login() -> tuple[Response, int]:
        if not _is_same_origin():
            return api_error(403, "CSRF_ERROR", "不正な送信元からのリクエストです。")

        body, err = _get_json_body()
        if err:
            return err

        raw_email = body.get("email")
        password = body.get("password")
        remember = body.get("remember", False)

        if not isinstance(raw_email, str):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "大学メール（@chibatech.ac.jp）のみログインできます。",
                {"email": "メールアドレスを入力してください。"},
            )
        email = raw_email.strip().lower()
        if not email or len(email) > MAX_EMAIL_LEN or not DOMAIN_REGEX.match(email):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "大学メール（@chibatech.ac.jp）のみログインできます。",
                {"email": "@chibatech.ac.jp のメールアドレスを指定してください。"},
            )

        if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LEN:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "パスワードを入力してください。",
                {"password": "必須項目です。"},
            )

        if not isinstance(remember, bool):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "ログイン状態保持フラグが不正です。",
                {"remember": "真偽値（true/false）を指定してください。"},
            )

        db = database.get_db()
        user = db.execute(
            "SELECT id, email, password_hash, current_semester FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            return api_error(
                401,
                "INVALID_CREDENTIALS",
                "メールアドレスまたはパスワードが違います。",
            )

        session.clear()
        session["user_id"] = user["id"]
        csrf_token = secrets.token_urlsafe(32)
        session["csrf_token"] = csrf_token
        session.permanent = remember

        return jsonify({
            "user": serialize_user(user),
            "csrfToken": csrf_token,
        }), 200

    @app.post("/api/auth/logout")
    @require_auth(require_csrf=True)
    def logout() -> tuple[Response, int]:
        session.clear()
        return jsonify({"message": "ログアウトしました。"}), 200

    @app.get("/api/auth/me")
    @require_auth(require_csrf=False)
    def auth_me() -> tuple[Response, int]:
        csrf_token = ensure_csrf_token()
        return jsonify({
            "user": serialize_user(g.current_user),
            "csrfToken": csrf_token,
        }), 200

    @app.put("/api/auth/semester")
    @require_auth(require_csrf=True)
    def update_semester() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        semester = _validate_semester(body.get("semester"))
        if not semester:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "学期は「前期」または「後期」を指定してください。",
                {"semester": "前期 または 後期 を指定してください。"},
            )

        db = database.get_db()
        db.execute(
            "UPDATE users SET current_semester = ? WHERE id = ?",
            (semester, g.current_user["id"]),
        )
        db.commit()

        updated = db.execute(
            "SELECT id, email, current_semester FROM users WHERE id = ?",
            (g.current_user["id"],),
        ).fetchone()
        return jsonify({"user": serialize_user(updated)}), 200

    # --- 課題（提出物）API ---

    @app.get("/api/assignments")
    @require_auth(require_csrf=False)
    def list_assignments() -> tuple[Response, int]:
        semester, sem_err = _resolve_semester_param(g.current_user)
        if sem_err:
            return sem_err

        day, period, filter_err = _resolve_day_period_filters()
        if filter_err:
            return filter_err

        is_completed_param = request.args.get("isCompleted")
        is_completed_filter: Optional[int] = None
        if is_completed_param is not None:
            lowered = is_completed_param.strip().lower()
            if lowered == "true":
                is_completed_filter = 1
            elif lowered == "false":
                is_completed_filter = 0
            else:
                return api_error(
                    400,
                    "VALIDATION_ERROR",
                    "isCompletedパラメータが不正です。",
                    {"isCompleted": "true または false を指定してください。"},
                )

        conditions = ["a.user_id = ?", "a.semester = ?"]
        params: list[Any] = [g.current_user["id"], semester]
        if day is not None:
            conditions.append("a.day = ?")
            params.append(day)
        if period is not None:
            conditions.append("a.period = ?")
            params.append(period)
        if is_completed_filter is not None:
            conditions.append("a.is_completed = ?")
            params.append(is_completed_filter)

        where_clause = " AND ".join(conditions)
        db = database.get_db()
        rows = db.execute(
            f"SELECT a.id, a.semester, a.day, a.period, a.title, a.deadline, "
            f"a.is_completed, a.memo, COALESCE(l.name, '授業名未設定') AS lecture_name "
            f"FROM assignments a "
            f"LEFT JOIN lectures l ON l.user_id = a.user_id AND l.semester = a.semester "
            f"AND l.day = a.day AND l.period = a.period "
            f"WHERE {where_clause} "
            f"ORDER BY a.deadline ASC, a.id ASC",
            params,
        ).fetchall()

        return jsonify({
            "semester": semester,
            "assignments": [serialize_assignment(row, include_semester=False) for row in rows],
        }), 200

    @app.get("/api/assignments/<assignment_id_raw>")
    @require_auth(require_csrf=False)
    def get_assignment(assignment_id_raw: str) -> tuple[Response, int]:
        assignment_id = _parse_positive_int(assignment_id_raw)
        if assignment_id is None:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "課題IDの形式が不正です。",
                {"assignment_id": "正の整数を指定してください。"},
            )

        db = database.get_db()
        row = _fetch_assignment_row(db, assignment_id)
        if row is None:
            return api_error(404, "NOT_FOUND", "指定された課題が見つかりません。")
        if row["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーのデータにはアクセスできません。")

        return jsonify({"assignment": serialize_assignment(row)}), 200

    @app.post("/api/assignments")
    @require_auth(require_csrf=True)
    def create_assignment() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        semester = _validate_semester(body.get("semester"))
        day = _validate_day(body.get("day"))
        period = _validate_period(body.get("period"))
        title = _validate_text(body.get("title"), MAX_TITLE_LEN)
        deadline = _validate_deadline(body.get("deadline"))

        details: dict[str, str] = {}
        if not semester:
            details["semester"] = "前期 または 後期 を指定してください。"
        if not day:
            details["day"] = "月〜土 のいずれかを指定してください。"
        if period is None:
            details["period"] = "1〜10の整数を指定してください。"
        if not title:
            details["title"] = f"1〜{MAX_TITLE_LEN}文字の提出物名を入力してください。"
        if not deadline:
            details["deadline"] = "YYYY-MM-DD形式で有効な日付を指定してください。"

        memo: Optional[str] = None
        if "memo" in body and body["memo"] is not None:
            if not isinstance(body["memo"], str) or len(body["memo"]) > MAX_MEMO_LEN:
                details["memo"] = f"{MAX_MEMO_LEN}文字以内の文字列を指定してください。"
            else:
                memo = body["memo"].strip() or None

        if details:
            return api_error(400, "VALIDATION_ERROR", "入力内容が不正です。", details)

        db = database.get_db()
        lecture = db.execute(
            "SELECT id FROM lectures WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).fetchone()
        if lecture is None:
            return api_error(
                422,
                "LECTURE_NOT_FOUND",
                "先にこの曜日・時限の授業を登録してください。",
            )

        cursor = db.execute(
            "INSERT INTO assignments (user_id, semester, day, period, title, deadline, is_completed, memo) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (g.current_user["id"], semester, day, period, title, deadline, memo),
        )
        db.commit()

        row = _fetch_assignment_row(db, cursor.lastrowid)
        return jsonify({"assignment": serialize_assignment(row)}), 201

    @app.patch("/api/assignments/<assignment_id_raw>")
    @require_auth(require_csrf=True)
    def update_assignment(assignment_id_raw: str) -> tuple[Response, int]:
        assignment_id = _parse_positive_int(assignment_id_raw)
        if assignment_id is None:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "課題IDの形式が不正です。",
                {"assignment_id": "正の整数を指定してください。"},
            )

        db = database.get_db()
        row = _fetch_assignment_row(db, assignment_id)
        if row is None:
            return api_error(404, "NOT_FOUND", "指定された課題が見つかりません。")
        if row["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーのデータを変更することはできません。")

        body, err = _get_json_body()
        if err:
            return err

        updates: list[str] = []
        params: list[Any] = []
        details: dict[str, str] = {}

        if "title" in body:
            title = _validate_text(body["title"], MAX_TITLE_LEN)
            if not title:
                details["title"] = f"1〜{MAX_TITLE_LEN}文字の提出物名を入力してください。"
            else:
                updates.append("title = ?")
                params.append(title)

        if "deadline" in body:
            deadline = _validate_deadline(body["deadline"])
            if not deadline:
                details["deadline"] = "YYYY-MM-DD形式で有効な日付を指定してください。"
            else:
                updates.append("deadline = ?")
                params.append(deadline)

        if "isCompleted" in body:
            if not isinstance(body["isCompleted"], bool):
                details["isCompleted"] = "真偽値（true/false）を指定してください。"
            else:
                updates.append("is_completed = ?")
                params.append(1 if body["isCompleted"] else 0)

        if "memo" in body:
            raw_memo = body["memo"]
            if raw_memo is None:
                updates.append("memo = NULL")
            elif isinstance(raw_memo, str) and len(raw_memo) <= MAX_MEMO_LEN:
                updates.append("memo = ?")
                params.append(raw_memo.strip() or None)
            else:
                details["memo"] = f"{MAX_MEMO_LEN}文字以内の文字列またはnullを指定してください。"

        if details:
            return api_error(400, "VALIDATION_ERROR", "入力内容が不正です。", details)

        if not updates:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "更新対象フィールドを1つ以上指定してください。",
            )

        updates.append("updated_at = CURRENT_TIMESTAMP")
        params.append(assignment_id)

        db.execute(
            f"UPDATE assignments SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        db.commit()

        updated = _fetch_assignment_row(db, assignment_id)
        return jsonify({"assignment": serialize_assignment(updated)}), 200

    @app.delete("/api/assignments/<assignment_id_raw>")
    @require_auth(require_csrf=True)
    def delete_assignment(assignment_id_raw: str) -> tuple[Response, int]:
        assignment_id = _parse_positive_int(assignment_id_raw)
        if assignment_id is None:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "課題IDの形式が不正です。",
                {"assignment_id": "正の整数を指定してください。"},
            )

        db = database.get_db()
        row = _fetch_assignment_row(db, assignment_id)
        if row is None:
            return api_error(404, "NOT_FOUND", "指定された課題が見つかりません。")
        if row["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーのデータを削除することはできません。")

        db.execute("DELETE FROM notification_logs WHERE assignment_id = ?", (assignment_id,))
        db.execute("DELETE FROM assignments WHERE id = ?", (assignment_id,))
        db.commit()

        return jsonify({
            "message": "提出物を削除しました。",
            "deletedId": assignment_id,
        }), 200

    # --- 講義（時間割）API ---

    @app.get("/api/lectures")
    @require_auth(require_csrf=False)
    def list_lectures() -> tuple[Response, int]:
        semester, sem_err = _resolve_semester_param(g.current_user)
        if sem_err:
            return sem_err

        db = database.get_db()
        rows = db.execute(
            f"SELECT day, period, name FROM lectures "
            f"WHERE user_id = ? AND semester = ? "
            f"ORDER BY period ASC, {DAY_ORDER_SQL}",
            (g.current_user["id"], semester),
        ).fetchall()

        return jsonify({
            "semester": semester,
            "lectures": [
                {"day": row["day"], "period": row["period"], "name": row["name"]}
                for row in rows
            ],
        }), 200

    @app.put("/api/lectures")
    @require_auth(require_csrf=True)
    def upsert_lecture() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        semester = _validate_semester(body.get("semester"))
        day = _validate_day(body.get("day"))
        period = _validate_period(body.get("period"))
        name = _validate_text(body.get("name"), MAX_TITLE_LEN)

        details: dict[str, str] = {}
        if not semester:
            details["semester"] = "前期 または 後期 を指定してください。"
        if not day:
            details["day"] = "月〜土 のいずれかを指定してください。"
        if period is None:
            details["period"] = "1〜10の整数を指定してください。"
        if not name:
            details["name"] = "空文字は指定できません。"

        if details:
            msg = "講義名を入力してください。" if list(details.keys()) == ["name"] else "入力内容が不正です。"
            return api_error(400, "VALIDATION_ERROR", msg, details)

        db = database.get_db()
        existing = db.execute(
            "SELECT id FROM lectures WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).fetchone()

        if existing is not None:
            db.execute("UPDATE lectures SET name = ? WHERE id = ?", (name, existing["id"]))
            db.commit()
            return jsonify({
                "message": "講義名を更新しました。",
                "lecture": {
                    "semester": semester,
                    "day": day,
                    "period": period,
                    "name": name,
                },
            }), 200

        db.execute(
            "INSERT INTO lectures (user_id, semester, day, period, name) VALUES (?, ?, ?, ?, ?)",
            (g.current_user["id"], semester, day, period, name),
        )
        db.commit()
        return jsonify({
            "message": "講義名を登録しました。",
            "lecture": {
                "semester": semester,
                "day": day,
                "period": period,
                "name": name,
            },
        }), 201

    @app.delete("/api/lectures")
    @require_auth(require_csrf=True)
    def delete_lecture() -> tuple[Response, int]:
        semester_raw = request.args.get("semester")
        day_raw = request.args.get("day")
        period_raw = request.args.get("period")

        details: dict[str, str] = {}
        semester = _validate_semester(semester_raw) if semester_raw is not None else None
        day = _validate_day(day_raw) if day_raw is not None else None
        period: Optional[int] = None
        if period_raw is not None:
            parsed_p = _parse_positive_int(period_raw)
            if parsed_p is not None and 1 <= parsed_p <= 10:
                period = parsed_p

        if semester_raw is None:
            details["semester"] = "必須項目です。"
        elif semester is None:
            details["semester"] = "前期 または 後期 を指定してください。"

        if day_raw is None:
            details["day"] = "必須項目です。"
        elif day is None:
            details["day"] = "月〜土 のいずれかを指定してください。"

        if period_raw is None:
            details["period"] = "必須項目です。"
        elif period is None:
            details["period"] = "1〜10の整数を指定してください。"

        if details:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "学期・曜日・時限をすべて指定してください。",
                details,
            )

        db = database.get_db()
        lecture = db.execute(
            "SELECT id, name FROM lectures WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).fetchone()
        if lecture is None:
            return api_error(
                404,
                "NOT_FOUND",
                "指定された学期・曜日・時限の講義が見つかりません。",
            )

        db.execute(
            "DELETE FROM notification_logs WHERE user_id = ? AND assignment_id IN ("
            "  SELECT id FROM assignments WHERE user_id = ? AND semester = ? AND day = ? AND period = ?"
            ")",
            (g.current_user["id"], g.current_user["id"], semester, day, period),
        )
        del_assignments = db.execute(
            "DELETE FROM assignments WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).rowcount
        del_items = db.execute(
            "DELETE FROM items WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).rowcount
        db.execute("DELETE FROM lectures WHERE id = ?", (lecture["id"],))
        db.commit()

        return jsonify({
            "message": "講義を削除しました。",
            "deletedLecture": {
                "semester": semester,
                "day": day,
                "period": period,
                "name": lecture["name"],
            },
            "deletedAssignmentsCount": del_assignments,
            "deletedItemsCount": del_items,
        }), 200

    @app.post("/api/lectures/import")
    @require_auth(require_csrf=True)
    def import_lectures() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        by_semester = body.get("lecturesBySemester")
        if not isinstance(by_semester, dict):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "lecturesBySemesterの形式が不正です。",
                {"lecturesBySemester": "前期・後期を含むオブジェクトを指定してください。"},
            )

        validated_rows: list[tuple[int, str, str, int, str]] = []
        counts: dict[str, int] = {}

        for term in SEMESTERS:
            entries = by_semester.get(term)
            if not isinstance(entries, list):
                return api_error(
                    400,
                    "VALIDATION_ERROR",
                    f"{term}の講義一覧が不正です。",
                    {term: "講義オブジェクトの配列を指定してください。"},
                )

            seen_slots: set[tuple[str, int]] = set()
            for idx, entry in enumerate(entries):
                if not isinstance(entry, dict):
                    return api_error(
                        400,
                        "VALIDATION_ERROR",
                        f"{term}の{idx + 1}件目の形式が不正です。",
                    )
                day = _validate_day(entry.get("day"))
                period = _validate_period(entry.get("period"))
                name = _validate_text(entry.get("name"), MAX_TITLE_LEN)
                if not day or period is None or not name:
                    return api_error(
                        400,
                        "VALIDATION_ERROR",
                        f"{term}の{idx + 1}件目の講義データに不正な値があります。",
                    )
                slot = (day, period)
                if slot in seen_slots:
                    return api_error(
                        400,
                        "VALIDATION_ERROR",
                        f"{term}の{day}曜日{period}限が重複しています。",
                    )
                seen_slots.add(slot)
                validated_rows.append((g.current_user["id"], term, day, period, name))

            counts[term] = len(entries)

        db = database.get_db()
        try:
            db.execute("DELETE FROM lectures WHERE user_id = ?", (g.current_user["id"],))
            if validated_rows:
                db.executemany(
                    "INSERT INTO lectures (user_id, semester, day, period, name) VALUES (?, ?, ?, ?, ?)",
                    validated_rows,
                )
            db.commit()
        except sqlite3.Error:
            db.rollback()
            return api_error(500, "INTERNAL_SERVER_ERROR", "時間割の反映に失敗しました。")

        return jsonify({
            "message": "インポートを反映しました。",
            "counts": counts,
        }), 200

    # --- 持ち物管理 API ---

    @app.get("/api/items")
    @require_auth(require_csrf=False)
    def list_items() -> tuple[Response, int]:
        semester, sem_err = _resolve_semester_param(g.current_user)
        if sem_err:
            return sem_err

        day, period, filter_err = _resolve_day_period_filters()
        if filter_err:
            return filter_err

        conditions = ["i.user_id = ?", "i.semester = ?"]
        params: list[Any] = [g.current_user["id"], semester]
        if day is not None:
            conditions.append("i.day = ?")
            params.append(day)
        if period is not None:
            conditions.append("i.period = ?")
            params.append(period)

        where_clause = " AND ".join(conditions)
        db = database.get_db()
        rows = db.execute(
            f"SELECT i.id, i.semester, i.day, i.period, i.title, i.checked, "
            f"COALESCE(l.name, '授業名未設定') AS lecture_name "
            f"FROM items i "
            f"LEFT JOIN lectures l ON l.user_id = i.user_id AND l.semester = i.semester "
            f"AND l.day = i.day AND l.period = i.period "
            f"WHERE {where_clause} "
            f"ORDER BY CASE i.day "
            f"WHEN '月' THEN 0 WHEN '火' THEN 1 WHEN '水' THEN 2 "
            f"WHEN '木' THEN 3 WHEN '金' THEN 4 WHEN '土' THEN 5 ELSE 9 END, "
            f"i.period ASC, i.id ASC",
            params,
        ).fetchall()

        return jsonify({
            "semester": semester,
            "items": [serialize_item(row, include_semester=False) for row in rows],
        }), 200

    @app.post("/api/items")
    @require_auth(require_csrf=True)
    def create_item() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        semester = _validate_semester(body.get("semester"))
        day = _validate_day(body.get("day"))
        period = _validate_period(body.get("period"))
        title = _validate_text(body.get("title"), MAX_TITLE_LEN)

        details: dict[str, str] = {}
        if not semester:
            details["semester"] = "前期 または 後期 を指定してください。"
        if not day:
            details["day"] = "月〜土 のいずれかを指定してください。"
        if period is None:
            details["period"] = "1〜10の整数を指定してください。"
        if not title:
            details["title"] = f"1〜{MAX_TITLE_LEN}文字の持ち物名を入力してください。"

        if details:
            return api_error(400, "VALIDATION_ERROR", "入力内容が不正です。", details)

        db = database.get_db()
        lecture = db.execute(
            "SELECT id FROM lectures WHERE user_id = ? AND semester = ? AND day = ? AND period = ?",
            (g.current_user["id"], semester, day, period),
        ).fetchone()
        if lecture is None:
            return api_error(
                422,
                "LECTURE_NOT_FOUND",
                "先にこの曜日・時限の授業を登録してください。",
            )

        cursor = db.execute(
            "INSERT INTO items (user_id, semester, day, period, title, checked) VALUES (?, ?, ?, ?, ?, 0)",
            (g.current_user["id"], semester, day, period, title),
        )
        db.commit()

        row = _fetch_item_row(db, cursor.lastrowid)
        return jsonify({"item": serialize_item(row)}), 201

    @app.patch("/api/items/<item_id_raw>")
    @require_auth(require_csrf=True)
    def update_item(item_id_raw: str) -> tuple[Response, int]:
        item_id = _parse_positive_int(item_id_raw)
        if item_id is None:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "持ち物IDの形式が不正です。",
                {"item_id": "正の整数を指定してください。"},
            )

        db = database.get_db()
        row = _fetch_item_row(db, item_id)
        if row is None:
            return api_error(404, "NOT_FOUND", "指定された持ち物が見つかりません。")
        if row["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーのデータを変更することはできません。")

        body, err = _get_json_body()
        if err:
            return err

        updates: list[str] = []
        params: list[Any] = []
        details: dict[str, str] = {}

        if "checked" in body:
            if not isinstance(body["checked"], bool):
                details["checked"] = "真偽値（true/false）を指定してください。"
            else:
                updates.append("checked = ?")
                params.append(1 if body["checked"] else 0)

        if "title" in body:
            title = _validate_text(body["title"], MAX_TITLE_LEN)
            if not title:
                details["title"] = f"1〜{MAX_TITLE_LEN}文字の持ち物名を入力してください。"
            else:
                updates.append("title = ?")
                params.append(title)

        if details:
            return api_error(400, "VALIDATION_ERROR", "入力内容が不正です。", details)

        if not updates:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "更新対象フィールドを1つ以上指定してください。",
            )

        params.append(item_id)
        db.execute(f"UPDATE items SET {', '.join(updates)} WHERE id = ?", params)
        db.commit()

        updated = _fetch_item_row(db, item_id)
        return jsonify({"item": serialize_item(updated)}), 200

    @app.delete("/api/items/<item_id_raw>")
    @require_auth(require_csrf=True)
    def delete_item(item_id_raw: str) -> tuple[Response, int]:
        item_id = _parse_positive_int(item_id_raw)
        if item_id is None:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "持ち物IDの形式が不正です。",
                {"item_id": "正の整数を指定してください。"},
            )

        db = database.get_db()
        row = _fetch_item_row(db, item_id)
        if row is None:
            return api_error(404, "NOT_FOUND", "指定された持ち物が見つかりません。")
        if row["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーのデータを削除することはできません。")

        db.execute("DELETE FROM items WHERE id = ?", (item_id,))
        db.commit()

        return jsonify({
            "message": "持ち物を削除しました。",
            "deletedId": item_id,
        }), 200

    # --- 通知設定 API ---

    @app.get("/api/notifications/settings")
    @require_auth(require_csrf=False)
    def get_notification_settings() -> tuple[Response, int]:
        db = database.get_db()
        payload = _get_notification_settings_payload(db, g.current_user["id"])
        return jsonify(payload), 200

    @app.put("/api/notifications/settings")
    @require_auth(require_csrf=True)
    def update_notification_settings() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        deadline_notice = body.get("deadlineNotice")
        lecture_notice = body.get("lectureNotice")
        days_before = body.get("daysBefore")
        notify_time = _validate_notify_time(body.get("notifyTime"))

        details: dict[str, str] = {}
        if not isinstance(deadline_notice, bool):
            details["deadlineNotice"] = "真偽値（true/false）を指定してください。"
        if not isinstance(lecture_notice, bool):
            details["lectureNotice"] = "真偽値（true/false）を指定してください。"
        if not _is_valid_int(days_before) or not (0 <= days_before <= 30):
            details["daysBefore"] = "0〜30の整数を指定してください。"
        if not notify_time:
            details["notifyTime"] = "HH:MM形式で有効な時刻を指定してください。"

        if details:
            return api_error(400, "VALIDATION_ERROR", "通知設定の入力値が不正です。", details)

        db = database.get_db()
        db.execute(
            "INSERT INTO notification_settings (user_id, deadline_notice, lecture_notice, days_before, notify_time) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET "
            "deadline_notice = excluded.deadline_notice, "
            "lecture_notice = excluded.lecture_notice, "
            "days_before = excluded.days_before, "
            "notify_time = excluded.notify_time",
            (
                g.current_user["id"],
                1 if deadline_notice else 0,
                1 if lecture_notice else 0,
                days_before,
                notify_time,
            ),
        )
        db.commit()

        payload = _get_notification_settings_payload(db, g.current_user["id"])
        return jsonify(payload), 200

    @app.post("/api/notifications/sent")
    @require_auth(require_csrf=True)
    def record_notification_sent() -> tuple[Response, int]:
        body, err = _get_json_body()
        if err:
            return err

        if "notifiedAt" in body:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "notifiedAtはクライアントから指定できません。",
                {"notifiedAt": "通知日時はサーバー側で自動記録されます。"},
            )

        schedule_key = body.get("scheduleKey")
        if not isinstance(schedule_key, str):
            return api_error(
                400,
                "VALIDATION_ERROR",
                "scheduleKeyの形式が不正です。",
                {"scheduleKey": "<id>:<YYYY-MM-DD>:<daysBefore>:<HH:MM> 形式で指定してください。"},
            )

        match = SCHEDULE_KEY_REGEX.match(schedule_key)
        if not match:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "scheduleKeyの形式が不正です。",
                {"scheduleKey": "<id>:<YYYY-MM-DD>:<daysBefore>:<HH:MM> 形式で指定してください。"},
            )

        assignment_id = int(match.group(1))
        key_deadline = _validate_deadline(match.group(2))
        key_days = int(match.group(3))
        key_time = _validate_notify_time(match.group(4))

        if assignment_id <= 0 or not key_deadline or not (0 <= key_days <= 30) or not key_time:
            return api_error(
                400,
                "VALIDATION_ERROR",
                "scheduleKeyの形式が不正です。",
                {"scheduleKey": "<id>:<YYYY-MM-DD>:<daysBefore>:<HH:MM> 形式で指定してください。"},
            )

        db = database.get_db()
        assignment = db.execute(
            "SELECT id, user_id FROM assignments WHERE id = ?",
            (assignment_id,),
        ).fetchone()
        if assignment is None:
            return api_error(404, "NOT_FOUND", "対象の課題が見つかりません。")
        if assignment["user_id"] != g.current_user["id"]:
            return api_error(403, "FORBIDDEN", "他のユーザーの課題には通知記録を作成できません。")

        existing = db.execute(
            "SELECT notified_at FROM notification_logs WHERE user_id = ? AND schedule_key = ?",
            (g.current_user["id"], schedule_key),
        ).fetchone()
        if existing is not None:
            return jsonify({
                "scheduleKey": schedule_key,
                "notifiedAt": existing["notified_at"],
            }), 200

        notified_at = int(time.time() * 1000)
        db.execute(
            "INSERT INTO notification_logs (user_id, assignment_id, schedule_key, notified_at) "
            "VALUES (?, ?, ?, ?)",
            (g.current_user["id"], assignment_id, schedule_key, notified_at),
        )
        db.commit()

        return jsonify({
            "scheduleKey": schedule_key,
            "notifiedAt": notified_at,
        }), 201

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_ENV", "development").strip().lower() != "production"
    app.run(host=host, port=port, debug=debug)
