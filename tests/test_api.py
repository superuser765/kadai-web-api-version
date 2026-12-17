"""時間割・課題・持ち物管理 Web API の自動テストスイート。"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app


@pytest.fixture()
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "test_timetable.db")


@pytest.fixture()
def app(db_path: str):
    flask_app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": db_path,
            "SECRET_KEY": "test-secret-key-for-pytest-only",
        }
    )
    yield flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


def register_and_login(
    client,
    email: str = "s23c1001@chibatech.ac.jp",
    password: str = "securePassword123",
    remember: bool = False,
) -> tuple[dict, str]:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": password,
            "passwordConfirm": password,
        },
    )
    assert reg_res.status_code == 201, reg_res.get_json()

    login_res = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password,
            "remember": remember,
        },
    )
    assert login_res.status_code == 200, login_res.get_json()
    payload = login_res.get_json()
    return payload["user"], payload["csrfToken"]


def csrf_headers(token: str) -> dict[str, str]:
    return {"X-CSRF-Token": token}


# ---------------------------------------------------------------------------
# 1. 画面配信 & アカウント登録・ログイン・ログアウト
# ---------------------------------------------------------------------------


def test_index_page_and_csrf_meta(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
    html = res.get_data(as_text=True)
    assert 'meta name="csrf-token"' in html
    assert "api.js" in html
    assert "schedule.js" in html
    assert "notification-time.js" in html

    for asset in (
        "/static/api.js",
        "/static/schedule.js",
        "/static/notification-time.js",
        "/static/style.css",
        "/static/notification-time.css",
    ):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200


def test_register_login_me_and_logout(client, db_path: str):
    reg_res = client.post(
        "/api/auth/register",
        json={
            "email": "S23C1001@chibatech.ac.jp ",
            "password": "mySecurePassword123",
            "passwordConfirm": "mySecurePassword123",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.get_json()
    assert reg_data["user"]["email"] == "s23c1001@chibatech.ac.jp"
    assert reg_data["user"]["currentSemester"] == "後期"
    assert "password" not in reg_data["user"]
    assert "password_hash" not in reg_data["user"]

    # 重複登録は409 Conflict
    dup_res = client.post(
        "/api/auth/register",
        json={
            "email": "s23c1001@chibatech.ac.jp",
            "password": "mySecurePassword123",
            "passwordConfirm": "mySecurePassword123",
        },
    )
    assert dup_res.status_code == 409
    assert dup_res.get_json()["error"]["code"] == "ACCOUNT_ALREADY_EXISTS"

    # SQLiteに平文パスワードが保存されていないことを確認
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT password_hash FROM users WHERE email = ?",
        ("s23c1001@chibatech.ac.jp",),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] != "mySecurePassword123"
    assert ":" in row[0]

    # ログイン失敗（誤パスワード）
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "s23c1001@chibatech.ac.jp", "password": "wrongPassword123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.get_json()["error"]["code"] == "INVALID_CREDENTIALS"

    # ログイン成功（remember=True）
    login_res = client.post(
        "/api/auth/login",
        json={
            "email": "s23c1001@chibatech.ac.jp",
            "password": "mySecurePassword123",
            "remember": True,
        },
    )
    assert login_res.status_code == 200
    set_cookie = login_res.headers.get("Set-Cookie", "")
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie
    assert "Expires=" in set_cookie
    csrf = login_res.get_json()["csrfToken"]

    # セッション確認
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["email"] == "s23c1001@chibatech.ac.jp"

    # ログアウト
    logout_res = client.post("/api/auth/logout", headers=csrf_headers(csrf))
    assert logout_res.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


# ---------------------------------------------------------------------------
# 2. 未認証ユーザーからのAPIアクセス拒否
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/auth/me", None),
        ("POST", "/api/auth/logout", None),
        ("PUT", "/api/auth/semester", {"semester": "前期"}),
        ("GET", "/api/lectures", None),
        ("PUT", "/api/lectures", {"semester": "後期", "day": "月", "period": 1, "name": "test"}),
        ("DELETE", "/api/lectures?semester=後期&day=月&period=1", None),
        ("POST", "/api/lectures/import", {"lecturesBySemester": {"前期": [], "後期": []}}),
        ("GET", "/api/assignments", None),
        ("GET", "/api/assignments/1", None),
        ("POST", "/api/assignments", {"semester": "後期", "day": "月", "period": 1, "title": "a", "deadline": "2026-12-20"}),
        ("PATCH", "/api/assignments/1", {"title": "b"}),
        ("DELETE", "/api/assignments/1", None),
        ("GET", "/api/items", None),
        ("POST", "/api/items", {"semester": "後期", "day": "月", "period": 1, "title": "pen"}),
        ("PATCH", "/api/items/1", {"checked": True}),
        ("DELETE", "/api/items/1", None),
        ("GET", "/api/notifications/settings", None),
        ("PUT", "/api/notifications/settings", {"deadlineNotice": True, "lectureNotice": False, "daysBefore": 1, "notifyTime": "09:00"}),
        ("POST", "/api/notifications/sent", {"scheduleKey": "1:2026-12-20:1:09:00"}),
    ],
)
def test_unauthenticated_access_rejected(client, method: str, path: str, body):
    res = client.open(path, method=method, json=body)
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "UNAUTHORIZED"


# ---------------------------------------------------------------------------
# 3. 時間割の登録・取得・更新・削除
# ---------------------------------------------------------------------------


def test_lecture_crud_and_cascade_delete(client):
    _, csrf = register_and_login(client)

    # 初期講義が後期のデフォルト8件であること
    res = client.get("/api/lectures?semester=後期")
    assert res.status_code == 200
    assert len(res.get_json()["lectures"]) == 8

    # 新規講義登録 (201 Created)
    create_res = client.put(
        "/api/lectures",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "火", "period": 1, "name": "ソフトウェア工学"},
    )
    assert create_res.status_code == 201
    assert create_res.get_json()["lecture"]["name"] == "ソフトウェア工学"

    # 既存講義更新 (200 OK)
    update_res = client.put(
        "/api/lectures",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "火", "period": 1, "name": "ソフトウェア工学応用"},
    )
    assert update_res.status_code == 200
    assert update_res.get_json()["lecture"]["name"] == "ソフトウェア工学応用"

    # 紐づく課題と持ち物を登録
    a_res = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "火",
            "period": 1,
            "title": "設計書",
            "deadline": "2026-12-20",
        },
    )
    assert a_res.status_code == 201
    a_id = a_res.get_json()["assignment"]["id"]

    # 通知済みログも作成
    sent_res = client.post(
        "/api/notifications/sent",
        headers=csrf_headers(csrf),
        json={"scheduleKey": f"{a_id}:2026-12-20:1:09:00"},
    )
    assert sent_res.status_code == 201

    i_res = client.post(
        "/api/items",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "火", "period": 1, "title": "ノートPC"},
    )
    assert i_res.status_code == 201

    # 講義削除で課題・持ち物・通知済みログが連動削除されること
    del_res = client.delete(
        "/api/lectures?semester=後期&day=火&period=1",
        headers=csrf_headers(csrf),
    )
    assert del_res.status_code == 200
    del_data = del_res.get_json()
    assert del_data["deletedAssignmentsCount"] == 1
    assert del_data["deletedItemsCount"] == 1

    assert client.get(f"/api/assignments/{a_id}").status_code == 404
    assert client.get("/api/items?semester=後期&day=火&period=1").get_json()["items"] == []
    settings_data = client.get("/api/notifications/settings").get_json()
    assert settings_data["notifiedKeys"] == {}

    # 存在しない講義の削除は404
    assert (
        client.delete(
            "/api/lectures?semester=後期&day=火&period=1",
            headers=csrf_headers(csrf),
        ).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# 4. 提出物の登録・取得・更新・削除（期限昇順・授業名表示・未登録講義拒否）
# ---------------------------------------------------------------------------


def test_assignment_crud_sorting_and_unregistered_lecture(client):
    _, csrf = register_and_login(client)

    # 未登録コマへの登録は422
    unreg = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "土",
            "period": 5,
            "title": "未登録課題",
            "deadline": "2026-12-20",
        },
    )
    assert unreg.status_code == 422
    assert unreg.get_json()["error"]["code"] == "LECTURE_NOT_FOUND"

    # 期限の逆順で2件登録
    r1 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "水",
            "period": 1,
            "title": "遅い課題",
            "deadline": "2026-12-28",
        },
    )
    r2 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "早い課題",
            "deadline": "2026-12-18",
        },
    )
    assert r1.status_code == 201 and r2.status_code == 201
    id1 = r1.get_json()["assignment"]["id"]
    id2 = r2.get_json()["assignment"]["id"]

    # 一覧取得はdeadline昇順 & lectureName付き
    list_res = client.get("/api/assignments?semester=後期")
    assert list_res.status_code == 200
    items = list_res.get_json()["assignments"]
    assert [x["title"] for x in items] == ["早い課題", "遅い課題"]
    assert items[0]["lectureName"] == "情報工学"
    assert items[1]["lectureName"] == "データベース"

    # 詳細取得 & 部分更新
    detail_res = client.get(f"/api/assignments/{id2}")
    assert detail_res.status_code == 200
    assert detail_res.get_json()["assignment"]["isCompleted"] is False

    patch_res = client.patch(
        f"/api/assignments/{id2}",
        headers=csrf_headers(csrf),
        json={"isCompleted": True, "memo": "提出済み"},
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["assignment"]["isCompleted"] is True
    assert patch_res.get_json()["assignment"]["memo"] == "提出済み"

    # 削除
    del_res = client.delete(f"/api/assignments/{id1}", headers=csrf_headers(csrf))
    assert del_res.status_code == 200
    assert del_res.get_json()["deletedId"] == id1
    remaining = client.get("/api/assignments?semester=後期").get_json()["assignments"]
    assert len(remaining) == 1


# ---------------------------------------------------------------------------
# 5. 持ち物の登録・取得・更新・削除
# ---------------------------------------------------------------------------


def test_item_crud_and_checked_toggle(client):
    _, csrf = register_and_login(client)

    # 未登録コマへの持ち物登録は422
    unreg = client.post(
        "/api/items",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "土", "period": 9, "title": "教科書"},
    )
    assert unreg.status_code == 422
    assert unreg.get_json()["error"]["code"] == "LECTURE_NOT_FOUND"

    # 登録
    c_res = client.post(
        "/api/items",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "月", "period": 1, "title": "関数電卓"},
    )
    assert c_res.status_code == 201
    item = c_res.get_json()["item"]
    assert item["checked"] is False
    assert item["lectureName"] == "情報工学"

    # 取得
    g_res = client.get("/api/items?semester=後期")
    assert g_res.status_code == 200
    assert len(g_res.get_json()["items"]) == 1

    # checked更新
    p_res = client.patch(
        f"/api/items/{item['id']}",
        headers=csrf_headers(csrf),
        json={"checked": True},
    )
    assert p_res.status_code == 200
    assert p_res.get_json()["item"]["checked"] is True

    # 削除
    d_res = client.delete(f"/api/items/{item['id']}", headers=csrf_headers(csrf))
    assert d_res.status_code == 200
    assert client.get("/api/items?semester=後期").get_json()["items"] == []


# ---------------------------------------------------------------------------
# 6. 通知設定の取得・更新 & 通知済み記録
# ---------------------------------------------------------------------------


def test_notification_settings_and_sent_log(client):
    _, csrf = register_and_login(client)

    init_res = client.get("/api/notifications/settings")
    assert init_res.status_code == 200
    assert init_res.get_json() == {
        "deadlineNotice": True,
        "lectureNotice": False,
        "daysBefore": 1,
        "notifyTime": "09:00",
        "notifiedKeys": {},
    }

    upd_res = client.put(
        "/api/notifications/settings",
        headers=csrf_headers(csrf),
        json={
            "deadlineNotice": True,
            "lectureNotice": True,
            "daysBefore": 3,
            "notifyTime": "08:30",
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.get_json()["daysBefore"] == 3
    assert upd_res.get_json()["notifyTime"] == "08:30"
    assert upd_res.get_json()["lectureNotice"] is True

    # 課題を作成して通知済み記録（サーバー側タイムスタンプ記録）
    a_res = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "テスト課題",
            "deadline": "2026-12-20",
        },
    )
    a_id = a_res.get_json()["assignment"]["id"]
    key = f"{a_id}:2026-12-20:3:08:30"

    # クライアントからnotifiedAt指定は400で拒否
    tamper_res = client.post(
        "/api/notifications/sent",
        headers=csrf_headers(csrf),
        json={"scheduleKey": key, "notifiedAt": 12345},
    )
    assert tamper_res.status_code == 400

    # 新規記録は201
    s1 = client.post(
        "/api/notifications/sent",
        headers=csrf_headers(csrf),
        json={"scheduleKey": key},
    )
    assert s1.status_code == 201
    notified_at = s1.get_json()["notifiedAt"]
    assert isinstance(notified_at, int) and notified_at > 0

    # 重複記録は200で既存notifiedAtを保持
    s2 = client.post(
        "/api/notifications/sent",
        headers=csrf_headers(csrf),
        json={"scheduleKey": key},
    )
    assert s2.status_code == 200
    assert s2.get_json()["notifiedAt"] == notified_at


# ---------------------------------------------------------------------------
# 7. 不正な入力値の拒否
# ---------------------------------------------------------------------------


def test_validation_rejects_invalid_inputs(client):
    # 学外メール拒否
    r = client.post(
        "/api/auth/register",
        json={
            "email": "user@example.com",
            "password": "securePassword123",
            "passwordConfirm": "securePassword123",
        },
    )
    assert r.status_code == 400

    # 短いパスワード拒否
    r = client.post(
        "/api/auth/register",
        json={
            "email": "s23c1002@chibatech.ac.jp",
            "password": "short",
            "passwordConfirm": "short",
        },
    )
    assert r.status_code == 400

    _, csrf = register_and_login(client)

    # 不正な学期・曜日・時限・空講義名
    assert (
        client.put(
            "/api/lectures",
            headers=csrf_headers(csrf),
            json={"semester": "夏期", "day": "月", "period": 1, "name": "test"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            "/api/lectures",
            headers=csrf_headers(csrf),
            json={"semester": "後期", "day": "日", "period": 1, "name": "test"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            "/api/lectures",
            headers=csrf_headers(csrf),
            json={"semester": "後期", "day": "月", "period": 11, "name": "test"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            "/api/lectures",
            headers=csrf_headers(csrf),
            json={"semester": "後期", "day": "月", "period": 1, "name": "   "},
        ).status_code
        == 400
    )

    # 不正な日付（2月30日）
    assert (
        client.post(
            "/api/assignments",
            headers=csrf_headers(csrf),
            json={
                "semester": "後期",
                "day": "月",
                "period": 1,
                "title": "課題",
                "deadline": "2026-02-30",
            },
        ).status_code
        == 400
    )

    # 不正な通知設定（boolに代わってint、範囲外daysBefore、不正時刻）
    assert (
        client.put(
            "/api/notifications/settings",
            headers=csrf_headers(csrf),
            json={
                "deadlineNotice": True,
                "lectureNotice": False,
                "daysBefore": 31,
                "notifyTime": "25:99",
            },
        ).status_code
        == 400
    )

    # 講義削除で必須クエリ欠落
    assert (
        client.delete("/api/lectures?semester=後期&day=月", headers=csrf_headers(csrf)).status_code
        == 400
    )

    # 非数値ID
    assert client.get("/api/assignments/abc").status_code == 400


# ---------------------------------------------------------------------------
# 8. 他のユーザーのデータへのアクセス拒否
# ---------------------------------------------------------------------------


def test_cross_user_access_forbidden(app):
    client_a = app.test_client()
    client_b = app.test_client()

    _, csrf_a = register_and_login(client_a, "usera@chibatech.ac.jp", "passwordAlpha123")
    _, csrf_b = register_and_login(client_b, "userb@chibatech.ac.jp", "passwordBravo123")

    a_res = client_a.post(
        "/api/assignments",
        headers=csrf_headers(csrf_a),
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "Aの課題",
            "deadline": "2026-12-20",
        },
    )
    a_id = a_res.get_json()["assignment"]["id"]

    i_res = client_a.post(
        "/api/items",
        headers=csrf_headers(csrf_a),
        json={"semester": "後期", "day": "月", "period": 1, "title": "Aの持ち物"},
    )
    i_id = i_res.get_json()["item"]["id"]

    # User BからはAの一覧が見えない
    assert client_b.get("/api/assignments?semester=後期").get_json()["assignments"] == []
    assert client_b.get("/api/items?semester=後期").get_json()["items"] == []

    # User BによるAのリソースへの個別アクセスはすべて403 Forbidden
    assert client_b.get(f"/api/assignments/{a_id}").status_code == 403
    assert (
        client_b.patch(
            f"/api/assignments/{a_id}",
            headers=csrf_headers(csrf_b),
            json={"title": "乗っ取り"},
        ).status_code
        == 403
    )
    assert client_b.delete(f"/api/assignments/{a_id}", headers=csrf_headers(csrf_b)).status_code == 403
    assert (
        client_b.patch(
            f"/api/items/{i_id}",
            headers=csrf_headers(csrf_b),
            json={"checked": True},
        ).status_code
        == 403
    )
    assert client_b.delete(f"/api/items/{i_id}", headers=csrf_headers(csrf_b)).status_code == 403
    assert (
        client_b.post(
            "/api/notifications/sent",
            headers=csrf_headers(csrf_b),
            json={"scheduleKey": f"{a_id}:2026-12-20:1:09:00"},
        ).status_code
        == 403
    )


# ---------------------------------------------------------------------------
# 9. 前期・後期のデータ分離
# ---------------------------------------------------------------------------


def test_semester_isolation_and_switching(client):
    _, csrf = register_and_login(client)

    # 前期に同じ月曜1限の別講義を登録
    assert (
        client.put(
            "/api/lectures",
            headers=csrf_headers(csrf),
            json={"semester": "前期", "day": "月", "period": 1, "name": "前期基礎"},
        ).status_code
        == 201
    )

    # 前期と後期それぞれに提出物を登録
    assert (
        client.post(
            "/api/assignments",
            headers=csrf_headers(csrf),
            json={
                "semester": "前期",
                "day": "月",
                "period": 1,
                "title": "前期課題",
                "deadline": "2026-07-10",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/assignments",
            headers=csrf_headers(csrf),
            json={
                "semester": "後期",
                "day": "月",
                "period": 1,
                "title": "後期課題",
                "deadline": "2026-12-20",
            },
        ).status_code
        == 201
    )

    # 学期切り替えの永続化
    sw = client.put(
        "/api/auth/semester",
        headers=csrf_headers(csrf),
        json={"semester": "前期"},
    )
    assert sw.status_code == 200
    assert sw.get_json()["user"]["currentSemester"] == "前期"

    # semester省略時はcurrentSemester（前期）が使われる
    zenki_assignments = client.get("/api/assignments").get_json()["assignments"]
    assert [x["title"] for x in zenki_assignments] == ["前期課題"]

    # 後期の月曜1限を削除しても、前期の月曜1限は残ること
    assert (
        client.delete(
            "/api/lectures?semester=後期&day=月&period=1",
            headers=csrf_headers(csrf),
        ).status_code
        == 200
    )
    zenki_lectures = client.get("/api/lectures?semester=前期").get_json()["lectures"]
    assert any(l["day"] == "月" and l["period"] == 1 and l["name"] == "前期基礎" for l in zenki_lectures)
    assert len(client.get("/api/assignments?semester=前期").get_json()["assignments"]) == 1
    assert client.get("/api/assignments?semester=後期").get_json()["assignments"] == []


# ---------------------------------------------------------------------------
# 10. CSRF対策
# ---------------------------------------------------------------------------


def test_csrf_protection(client):
    _, csrf = register_and_login(client)

    # CSRFトークンなし
    res_no_token = client.post(
        "/api/assignments",
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "CSRFテスト",
            "deadline": "2026-12-20",
        },
    )
    assert res_no_token.status_code == 403
    assert res_no_token.get_json()["error"]["code"] == "CSRF_ERROR"

    # 不正なCSRFトークン
    res_bad_token = client.put(
        "/api/lectures",
        headers={"X-CSRF-Token": "invalid-token"},
        json={"semester": "後期", "day": "月", "period": 1, "name": "NG"},
    )
    assert res_bad_token.status_code == 403
    assert res_bad_token.get_json()["error"]["code"] == "CSRF_ERROR"

    # 別オリジンからの送信拒否
    res_bad_origin = client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"},
    )
    assert res_bad_origin.status_code == 403
    assert res_bad_origin.get_json()["error"]["code"] == "CSRF_ERROR"


# ---------------------------------------------------------------------------
# 11. データベースの永続化
# ---------------------------------------------------------------------------


def test_sqlite_persistence_across_app_instances(db_path: str):
    app1 = create_app(
        {"TESTING": True, "DATABASE_PATH": db_path, "SECRET_KEY": "persist-secret"}
    )
    c1 = app1.test_client()
    _, csrf1 = register_and_login(c1, "persist@chibatech.ac.jp", "persistPass1234")
    c1.put(
        "/api/lectures",
        headers=csrf_headers(csrf1),
        json={"semester": "前期", "day": "金", "period": 2, "name": "永続化講義"},
    )
    c1.post(
        "/api/assignments",
        headers=csrf_headers(csrf1),
        json={
            "semester": "前期",
            "day": "金",
            "period": 2,
            "title": "永続化課題",
            "deadline": "2026-07-01",
        },
    )
    c1.post(
        "/api/items",
        headers=csrf_headers(csrf1),
        json={"semester": "前期", "day": "金", "period": 2, "title": "永続化持ち物"},
    )

    # 別アプリインスタンス（サーバー再起動相当）から同一DBを参照
    app2 = create_app(
        {"TESTING": True, "DATABASE_PATH": db_path, "SECRET_KEY": "persist-secret"}
    )
    c2 = app2.test_client()
    login2 = c2.post(
        "/api/auth/login",
        json={"email": "persist@chibatech.ac.jp", "password": "persistPass1234"},
    )
    assert login2.status_code == 200
    assert any(
        l["name"] == "永続化講義"
        for l in c2.get("/api/lectures?semester=前期").get_json()["lectures"]
    )
    assert [
        a["title"]
        for a in c2.get("/api/assignments?semester=前期").get_json()["assignments"]
    ] == ["永続化課題"]
    assert [
        i["title"] for i in c2.get("/api/items?semester=前期").get_json()["items"]
    ] == ["永続化持ち物"]


# ---------------------------------------------------------------------------
# 12. Excelインポート（講義一括反映・提出物/持ち物保持・ロールバック）
# ---------------------------------------------------------------------------


def test_excel_import_replaces_lectures_and_preserves_assignments_and_items(client):
    _, csrf = register_and_login(client)

    # インポート前に課題と持ち物を登録
    a_res = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "水",
            "period": 1,
            "title": "保持される課題",
            "deadline": "2026-12-25",
        },
    )
    assert a_res.status_code == 201
    i_res = client.post(
        "/api/items",
        headers=csrf_headers(csrf),
        json={"semester": "後期", "day": "水", "period": 1, "title": "保持される持ち物"},
    )
    assert i_res.status_code == 201

    # 正常インポート
    imp_res = client.post(
        "/api/lectures/import",
        headers=csrf_headers(csrf),
        json={
            "lecturesBySemester": {
                "前期": [{"day": "月", "period": 1, "name": "データ構造"}],
                "後期": [{"day": "水", "period": 1, "name": "データベース特論"}],
            }
        },
    )
    assert imp_res.status_code == 200
    assert imp_res.get_json()["counts"] == {"前期": 1, "後期": 1}

    # 講義は置き換わり、課題と持ち物は保持され、新講義名が反映される
    assert len(client.get("/api/lectures?semester=後期").get_json()["lectures"]) == 1


def test_assignment_filters_and_session_remember_false(client):
    # remember=FalseではExpires属性なしのセッションCookieが発行される
    client.post(
        "/api/auth/register",
        json={
            "email": "filter@chibatech.ac.jp",
            "password": "filterPassword123",
            "passwordConfirm": "filterPassword123",
        },
    )
    login_res = client.post(
        "/api/auth/login",
        json={
            "email": "filter@chibatech.ac.jp",
            "password": "filterPassword123",
            "remember": False,
        },
    )
    assert login_res.status_code == 200
    set_cookie = login_res.headers.get("Set-Cookie", "")
    assert "HttpOnly" in set_cookie
    assert "Expires=" not in set_cookie
    csrf = login_res.get_json()["csrfToken"]

    a1 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "未完了課題",
            "deadline": "2026-12-20",
        },
    ).get_json()["assignment"]
    a2 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "水",
            "period": 1,
            "title": "完了課題",
            "deadline": "2026-12-21",
        },
    ).get_json()["assignment"]
    client.patch(
        f"/api/assignments/{a2['id']}",
        headers=csrf_headers(csrf),
        json={"isCompleted": True},
    )

    by_day = client.get("/api/assignments?semester=後期&day=月&period=1").get_json()["assignments"]
    assert [x["id"] for x in by_day] == [a1["id"]]

    completed = client.get("/api/assignments?semester=後期&isCompleted=true").get_json()["assignments"]
    assert [x["id"] for x in completed] == [a2["id"]]

    # 不正JSONボディは400
    bad_json = client.post(
        "/api/assignments",
        headers={**csrf_headers(csrf), "Content-Type": "application/json"},
        data="{invalid-json",
    )
    assert bad_json.status_code == 400

    kept_a = client.get("/api/assignments?semester=後期").get_json()["assignments"]
    assert len(kept_a) == 1
    assert kept_a[0]["title"] == "保持される課題"
    assert kept_a[0]["lectureName"] == "データベース特論"

    kept_i = client.get("/api/items?semester=後期").get_json()["items"]
    assert len(kept_i) == 1
    assert kept_i[0]["title"] == "保持される持ち物"
    assert kept_i[0]["lectureName"] == "データベース特論"

    # 不正データ（重複コマ）を含むインポートは400で既存講義を破壊しない
    bad_imp = client.post(
        "/api/lectures/import",
        headers=csrf_headers(csrf),
        json={
            "lecturesBySemester": {
                "前期": [
                    {"day": "月", "period": 1, "name": "A"},
                    {"day": "月", "period": 1, "name": "B"},
                ],
                "後期": [],
            }
        },
    )
    assert bad_imp.status_code == 400
    assert len(client.get("/api/lectures?semester=後期").get_json()["lectures"]) == 1


def test_assignment_filters_and_session_remember_false(client):
    # remember=FalseではExpires属性なしのセッションCookieが発行される
    client.post(
        "/api/auth/register",
        json={
            "email": "filter@chibatech.ac.jp",
            "password": "filterPassword123",
            "passwordConfirm": "filterPassword123",
        },
    )
    login_res = client.post(
        "/api/auth/login",
        json={
            "email": "filter@chibatech.ac.jp",
            "password": "filterPassword123",
            "remember": False,
        },
    )
    assert login_res.status_code == 200
    set_cookie = login_res.headers.get("Set-Cookie", "")
    assert "HttpOnly" in set_cookie
    assert "Expires=" not in set_cookie
    csrf = login_res.get_json()["csrfToken"]

    a1 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "月",
            "period": 1,
            "title": "未完了課題",
            "deadline": "2026-12-20",
        },
    ).get_json()["assignment"]
    a2 = client.post(
        "/api/assignments",
        headers=csrf_headers(csrf),
        json={
            "semester": "後期",
            "day": "水",
            "period": 1,
            "title": "完了課題",
            "deadline": "2026-12-21",
        },
    ).get_json()["assignment"]
    client.patch(
        f"/api/assignments/{a2['id']}",
        headers=csrf_headers(csrf),
        json={"isCompleted": True},
    )

    by_day = client.get("/api/assignments?semester=後期&day=月&period=1").get_json()["assignments"]
    assert [x["id"] for x in by_day] == [a1["id"]]

    completed = client.get("/api/assignments?semester=後期&isCompleted=true").get_json()["assignments"]
    assert [x["id"] for x in completed] == [a2["id"]]

    # 不正JSONボディは400
    bad_json = client.post(
        "/api/assignments",
        headers={**csrf_headers(csrf), "Content-Type": "application/json"},
        data="{invalid-json",
    )
    assert bad_json.status_code == 400

