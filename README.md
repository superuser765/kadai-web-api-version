# 時間割・課題・持ち物管理アプリ（Web API版）

## 1. システム概要

大学向けの時間割・提出物（課題）・持ち物・提出期限通知を一元管理するクライアント・サーバー型 Web アプリケーションです。  
フロントエンド（HTML / CSS / JavaScript）から `fetch()` を用いて Flask バックエンドの REST API を呼び出し、ユーザーごとのデータを SQLite データベースに永続化します。

### 主な機能

- アカウント登録・ログイン・ログアウト（`@chibatech.ac.jp` ドメイン限定、ログイン状態保持対応）
- 前期・後期の学期切り替えおよび選択状態の保持
- 時間割表（月〜土・1〜10限）の表示と講義の登録・変更・削除
- Excel 時間割（`.xlsx` / `.xls`）のクライアント側解析・プレビュー・一括インポート（既存の提出物・持ち物は保持）
- 講義ごとの提出物（課題）の登録・削除、提出期限昇順表示、授業名表示
- 講義ごとの持ち物の登録・削除・準備済みチェック切り替え、授業名表示
- 提出期限通知の設定（有効/無効、何日前・何時）、通知予定一覧表示、アプリ内トースト通知・ブラウザ通知、サーバー側での通知済み日時記録

### 実装済み機能と未実装（設定のみ）機能の区別

| 機能 | 状態 | 備考 |
|---|---|---|
| 提出期限の通知（ON/OFF・日数・時刻・トースト/ブラウザ通知・通知済み記録） | **実装済み** | 30秒周期で期限を監視し、`POST /api/notifications/sent` でサーバー側に通知日時を記録 |
| 講義開始の通知（`lectureNotice`） | **設定保存のみ実装** | 画面上のチェックボックス切り替えとサーバー保存（`PUT /api/notifications/settings`）のみ実装。講義開始前の自動通知処理は未実装 |
| 課題詳細取得・更新（`GET / PATCH /api/assignments/<id>`） | **バックエンドAPIのみ実装** | `docs/課題提出アプリ_WebAPI仕様書_修正版.md` の設計案に基づきAPIを実装済み。既存画面デザイン維持のため編集/完了チェックUIは未搭載 |

---

## 2. 使用技術

- **フロントエンド**: HTML5 / CSS3 / JavaScript (ES6+, Fetch API, SheetJS `xlsx@0.18.5`)
- **バックエンド**: Python 3 / Flask 3 / Werkzeug
- **データベース**: SQLite 3
- **通信方式**: REST API / HTTP / JSON
- **認証方式**: Cookie によるセッション認証（`HttpOnly`, `SameSite=Lax`）＋ CSRF トークン検証

---

## 3. システム構成

```
kadai-web-api-version/
├── app.py                   # Flaskアプリケーション本体・REST APIエンドポイント
├── database.py              # SQLite接続管理・schema.sqlによる初期化
├── schema.sql               # テーブル定義・外部キー制約・インデックス
├── requirements.txt         # Python依存パッケージ
├── README.md                # 本ドキュメント
├── .gitignore               # .env, instance/, *.db などの除外設定
├── .env.example             # 環境変数テンプレート
├── templates/
│   └── index.html           # 画面HTMLテンプレート（CSRFトークン埋め込み）
├── static/
│   ├── api.js               # fetch() 共通クライアント・CSRF/エラー処理
│   ├── schedule.js          # 画面制御・時間割/課題/持ち物/Excelインポート処理
│   ├── notification-time.js # 通知時間設定・期限監視・トースト/ブラウザ通知
│   ├── style.css            # 全体スタイルシート
│   └── notification-time.css# 通知パネル・トースト通知スタイルシート
├── instance/                # SQLiteデータベース格納先（Git管理対象外）
├── tests/
│   └── test_api.py          # pytest による Web API 自動テスト
└── docs/
    └── 課題提出アプリ_WebAPI仕様書_修正版.md
```

---

## 4. インストール方法

1. リポジトリを取得し、プロジェクトディレクトリへ移動します。

```bash
cd kadai-web-api-version
```

2. Python 仮想環境を作成し、依存パッケージをインストールします（下記OS別の手順を参照）。

3. `.env.example` をコピーして `.env` を作成し、安全な `SECRET_KEY` を設定します。

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

出力されたランダム文字列を `.env` の `SECRET_KEY=` に設定してください。

> **注意**: `.env` および `instance/`（SQLite ファイル）は `.gitignore` に登録されており、Git へコミットしないでください。

---

## 5. 起動方法

### Windows（PowerShell）での起動方法

```powershell
# 仮想環境の作成と有効化
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 依存パッケージのインストール
pip install -r requirements.txt

# 環境変数ファイルの準備（.env を編集して SECRET_KEY を設定）
Copy-Item .env.example .env

# アプリケーションの起動
python app.py
```

### Ubuntu（bash）での起動方法

```bash
# 仮想環境の作成と有効化
python3 -m venv .venv
source .venv/bin/activate

# 依存パッケージのインストール
pip install -r requirements.txt

# 環境変数ファイルの準備（.env を編集して SECRET_KEY を設定）
cp .env.example .env

# アプリケーションの起動
python3 app.py
```

初回起動時に `instance/timetable.db` が `schema.sql` に基づいて自動初期化されます。

---

## 6. ブラウザからのアクセス方法

サーバー起動後、ブラウザで以下の URL にアクセスしてください。

- **URL**: `http://127.0.0.1:5000/`

（`FLASK_HOST` / `FLASK_PORT` を変更した場合は対応するホスト・ポートへアクセスしてください）

---

## 7. Web API の利用例

認証後の状態変更リクエスト（`POST` / `PUT` / `PATCH` / `DELETE`）には、`POST /api/auth/login` または `GET /api/auth/csrf-token` で取得した `X-CSRF-Token` ヘッダーとセッション Cookie が必要です。

```bash
# 1. アカウント登録
curl -i -X POST http://127.0.0.1:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"s23c1000@chibatech.ac.jp","password":"mySecurePassword123","passwordConfirm":"mySecurePassword123"}'

# 2. ログイン（Cookieを保存し、レスポンスの csrfToken を確認）
curl -i -c cookies.txt -X POST http://127.0.0.1:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"s23c1000@chibatech.ac.jp","password":"mySecurePassword123","remember":true}'

# 3. 講義一覧の取得
curl -b cookies.txt "http://127.0.0.1:5000/api/lectures?semester=%E5%BE%8C%E6%9C%9F"

# 4. 提出物の登録（取得した csrfToken を指定）
curl -i -b cookies.txt -X POST http://127.0.0.1:5000/api/assignments \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrfToken>" \
  -d '{"semester":"後期","day":"月","period":1,"title":"第1回レポート","deadline":"2026-12-20"}'

# 5. 提出物一覧の取得（期限昇順）
curl -b cookies.txt "http://127.0.0.1:5000/api/assignments?semester=%E5%BE%8C%E6%9C%9F"
```

---

## 8. テストの実行方法

仮想環境を有効化した状態で `pytest` を実行します。

```bash
pytest -v tests/test_api.py
```

---

## 9. セキュリティ対策

- **パスワードハッシュ化**: `werkzeug.security.generate_password_hash` / `check_password_hash` を使用し、平文パスワードをDBやレスポンスへ保存・出力しません。
- **Cookieセッション認証**: `HttpOnly` および `SameSite=Lax` を付与した署名付きセッション Cookie を発行し、ログアウト時に `session.clear()` でセッションを破棄します。ログイン時にセッションを再生成してセッション固定攻撃を防ぎます。
- **CSRF対策**: 認証後の状態変更 API すべてで `X-CSRF-Token` ヘッダーとセッション内トークンの定数時間比較（`hmac.compare_digest`）を行い、`Origin` / `Referer` ヘッダーも検証します。
- **XSS対策**: フロントエンドの画面描画では `textContent` / `createElement` / `escapeHTML()` を使用し、サーバー側でも `Content-Security-Policy`、`X-Content-Type-Options: nosniff`、`X-Frame-Options: SAMEORIGIN` を付与しています。
- **SQLインジェクション対策**: すべての SQL クエリで `?` プレースホルダによるパラメータ化クエリを使用しています。
- **サーバー側入力検証・認可**: 学期・曜日・時限・日付・時刻・メールアドレスドメイン・文字列長をサーバー側で厳格に検証し、すべてのデータ取得・更新・削除でログイン中ユーザーの `user_id` 所有権チェックを行います。
- **機密情報の分離**: `SECRET_KEY` は環境変数（`.env`）から読み込み、ソースコードへ直接記述しません。本番環境（`FLASK_ENV=production`）では未設定・初期値のままの起動を拒否します。
- **本番環境での HTTPS 使用**: 本番環境で運用する際は必ず HTTPS（TLS）を有効にし、`.env` で `SESSION_COOKIE_SECURE=true` を設定してください。

---

## 10. 既存バージョンからの変更点とデータ移行

### 主な変更点

- 認証・データ保存先をブラウザの `localStorage`（Web Crypto API 暗号化）から Flask + SQLite のサーバー側管理へ移行しました。
- フロントエンドとバックエンドの通信を `fetch()` による JSON REST API 通信に変更しました。
- データの ID（課題 ID / 持ち物 ID）および通知済み日時（`notifiedAt`）をサーバー側で採番・記録するようにしました。
- 既存の `localStorage` キー（`timetable_accounts_v2`, `timetable_remember_login`, `timetable_notice_time_v1`）は本アプリから参照・削除しません。既存のローカルデータはブラウザ上にそのまま保持されます。

### 既存の暗号化データの安全な移行方法

旧バージョンで `localStorage`（`timetable_accounts_v2` / `timetable_notice_time_v1`）に暗号化保存していたデータを新バージョンへ移行する場合は、以下の手順を推奨します。

1. **旧バージョンの画面上で復号・エクスポートする**: 旧バージョンの暗号鍵やパスワードを新サーバーへ送信せず、ユーザー自身のブラウザ内で旧パスワードを用いて `decryptData()` で復号し、講義・提出物・持ち物・通知設定を JSON として書き出します。
2. **新バージョンへアカウント登録・ログインする**: 新しい Web API 版でアカウントを登録（`POST /api/auth/register`）し、Cookie セッションでログイン（`POST /api/auth/login`）します。
3. **API 経由で順次登録する**: ログイン後のセッションと CSRF トークンを用いて、`POST /api/lectures/import`（講義一括登録）、`POST /api/assignments`（課題登録）、`POST /api/items`（持ち物登録）、`PUT /api/notifications/settings`（通知設定更新）の順に登録します。
4. **移行確認後に旧データを削除する**: 新バージョンで全データの表示を確認したうえで、必要に応じてユーザー自身がブラウザ設定等から旧 `localStorage` データを削除してください。

---

## 11. GitHub Pages に関する制限

**GitHub Pages のみでは本アプリケーションのバックエンドを実行できません。**  
GitHub Pages は HTML / CSS / JavaScript などの静的ファイルのみを配信するホスティングサービスであり、Python / Flask サーバーの実行および SQLite データベースの永続化には対応していません。公開環境で運用する場合は、Python / Flask が動作するサーバー環境（VPS、PaaS、学内サーバー等）を用意し、HTTPS 構成でホストする必要があります。

---

## 12. 通知機能の動作条件と制限

- **タブを開いている間の動作**: 提出期限の監視処理は `notification-time.js` により 30 秒間隔で実行されるため、アプリを開いてログインしている状態で動作します（バックグラウンドの Web Push / Service Worker には未対応です）。
- **ブラウザ通知の許可**: デスクトップ通知（Web Notifications API）を利用するには、ユーザーによる通知権限の許可が必要です。ブラウザ側で非対応またはブロックされている場合は、画面右上のアプリ内トースト通知のみが表示されます。
- **HTTPS / localhost 要件**: 多くのモダンブラウザでは、`Notification` API を利用するために安全なコンテキスト（`https://` または `http://localhost` / `http://127.0.0.1`）が必要です。
- **未実装の通知**: 「講義開始の通知」はチェックボックスの ON/OFF 保存のみ対応しており、講義開始時刻に応じた通知の発火機能は未実装です。
