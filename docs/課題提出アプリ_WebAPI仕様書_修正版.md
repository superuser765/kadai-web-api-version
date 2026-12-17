# 課題提出アプリ（時間割管理アプリ）Web API 仕様書（修正版）

---

## 1. 文書概要

### 1.1 作成目的
本仕様書は、大学の授業課題として提出する自作Web APIの設計および仕様を定義するものである。  
対象フォルダ内に存在するフロントエンドのソースコード（HTML / CSS / JavaScript）を調査し、アプリで扱われているデータ構造・業務ロジック・画面操作に基づいて、課題（提出物）管理を中心としたWeb API仕様を整理している。

本修正版では、Flaskを用いたブラウザ向けWebアプリケーションへの移行を前提とし、認証方式のCookieセッション認証への統一、CSRF対策およびパスワードハッシュ保存の明記、講義登録・更新API（PUT）および講義削除API（DELETE）・通知済み記録API（POST）の仕様精緻化を行っている。

### 1.2 調査対象ファイルと確認状況
対象フォルダ内の全ファイル（`.git` および `.gitignore` を除く）を確認した結果を以下に示す。

| ファイル名 | 種別 | 確認できた主な内容 |
|---|---|---|
| `index.html` | HTML | ログイン・アカウント登録、時間割、講義詳細（持ち物・提出物設定）、提出物一覧、持ち物一覧、通知設定の各画面構造 |
| `schedule.js` | JavaScript | 認証（Web Crypto API による暗号化・`localStorage` 保存）、学期切替、講義CRUD、提出物CRUD（登録・表示・削除）、持ち物CRUD、Excel時間割インポート |
| `notification-time.js` | JavaScript | 提出期限通知の時間設定（何日前の何時）、30秒周期の期限監視、アプリ内トースト通知・ブラウザ通知、通知済み管理 |
| `style.css` | CSS | アプリ全体のレイアウトおよびレスポンシブデザイン |
| `notification-time.css` | CSS | 通知時間設定パネルおよびアプリ内トースト通知のスタイル |

### 1.3 未確認事項と本仕様書における位置づけ（重要）
調査の結果、対象フォルダ内には **Flaskのサーバーサイドプログラム（`.py` 等）およびデータベース定義ファイル（`.sql`、ORMモデル、マイグレーションファイル等）は存在しなかった**。また、フロントエンドのJavaScript内にも `fetch` や `XMLHttpRequest` 等のHTTP通信処理は**未実装**であり、現在はすべてブラウザ内の `localStorage` に暗号化保存するクライアント完結型構成となっている。

そのため、本仕様書では以下のルールで情報を厳密に区別して記載する。

- **実装済み（クライアント側・確認済み）**: 調査したHTML / JavaScriptのソースコードから直接確認できた画面要素、入力制約、データ項目、クライアント側処理ロジック。**サーバー側APIが実装済みであることを意味するものではない。**
- **未確認**: ソースコードがフォルダ内に存在しないため事実確認ができない項目（Flaskのルート定義・セッション/CSRF実装、実際のDBエンジン・テーブル名・カラム名・型・文字数上限・外部キー制約など）。
- **設計案（未実装）**: 未確認部分を補い、今後Flask等でバックエンドAPIを構築するために今回新たに設計したAPI仕様およびDB構成案。現時点では**すべて未実装**であり、推測で確定した事実として扱わず「設計案（未実装）」として明記する。

---

## 2. 現行実装機能と新規設計APIの区分一覧

下表のWeb APIはすべて **サーバー側未実装の「設計案」** である。現行フロントエンドの実装有無と区別して整理する。

| API番号 | 機能分類 | 機能名 | 現行フロントエンドの実装状況（確認済み・クライアント側のみ） | 今回設計するWeb API（設計案・未実装） | 認証要否 | 区分 |
|---|---|---|---|---|---|---|
| API-01 | 認証 | アカウント登録 | `localStorage` (`timetable_accounts_v2`) にソルト・暗号化済み初期データを保存 | `POST /api/auth/register` | 不要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-02 | 認証 | ログイン | `localStorage` から復号検証し、保持設定を `timetable_remember_login` に保存 | `POST /api/auth/login` | 不要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-03 | 認証 | ログアウト | メモリ上の鍵・状態破棄および `timetable_remember_login` 削除 | `POST /api/auth/logout` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-04 | 認証 | セッション確認 | 自動ログイン（`initializeApp`）で `localStorage` の鍵を復元（API通信は未実装） | `GET /api/auth/me` | 必要 | 新規設計API（設計案・未実装） |
| API-05 | 課題管理 | 課題一覧取得 | `assignments` 配列を表示（全件は `deadline` 昇順、講義別は `day`/`period` 抽出） | `GET /api/assignments` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-06 | 課題管理 | 課題詳細取得 | **未実装**（単体詳細取得処理なし、一覧から参照のみ） | `GET /api/assignments/<assignment_id>` | 必要 | 新規設計API（UI含め未実装・設計案） |
| API-07 | 課題管理 | 課題登録 | `assignments.push({ id, day, period, title, deadline })` | `POST /api/assignments` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-08 | 課題管理 | 課題更新 | **未実装**（タイトル・期限・提出済み状態・メモの変更UI/処理なし） | `PATCH /api/assignments/<assignment_id>` | 必要 | 新規設計API（UI含め未実装・設計案） |
| API-09 | 課題管理 | 課題削除 | `id` 一致で `assignments` から削除 | `DELETE /api/assignments/<assignment_id>` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-10 | 講義管理 | 講義一覧取得 | 学期ごとの `lectures` 配列を時間割表に描画 | `GET /api/lectures` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-11 | 講義管理 | 講義登録・変更 | `day`・`period` をキーに講義名を登録または上書き（選択中の学期内） | `PUT /api/lectures` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-12 | 講義管理 | 講義削除 | 選択中の学期内で同一 `day`・`period` の講義・課題・持ち物を削除 | `DELETE /api/lectures` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-13 | 講義管理 | 時間割一括反映 | Excel解析後の `前期`/`後期` 講義を上書き（提出物・持ち物は保持） | `POST /api/lectures/import` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-14 | 持ち物管理 | 持ち物一覧取得 | `items` 配列を表示（全件は曜日・時限順、講義別は抽出） | `GET /api/items` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-15 | 持ち物管理 | 持ち物登録 | `items.push({ id, day, period, title, checked: false })` | `POST /api/items` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-16 | 持ち物管理 | 持ち物更新 | チェックボックスで `checked` を `true`/`false` に切り替え | `PATCH /api/items/<item_id>` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-17 | 持ち物管理 | 持ち物削除 | `id` 一致で `items` から削除 | `DELETE /api/items/<item_id>` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-18 | 通知設定 | 通知設定取得 | `state` と `timetable_notice_time_v1` から読込 | `GET /api/notifications/settings` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-19 | 通知設定 | 通知設定更新 | `deadlineNotice`, `lectureNotice`, `daysBefore`, `notifyTime` を保存 | `PUT /api/notifications/settings` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |
| API-20 | 通知設定 | 通知済み記録 | クライアント側で `notifiedKeys[key] = now.getTime()` を記録（APIはサーバー側で通知日時を記録） | `POST /api/notifications/sent` | 必要 | クライアント実装済み機能のAPI化（設計案・未実装） |

---

## 3. 現行データ構造とデータベース設計案

### 3.1 現行フロントエンドのデータ構造（ソースコードより確認済み）
現在、`schedule.js` および `notification-time.js` で扱われているJSONオブジェクト構造は以下の通りである（すべてクライアント側の `localStorage` 内に暗号化保存されている）。

1. **アプリ状態オブジェクト（`state`）**
   ```json
   {
     "semester": "後期",
     "lecturesBySemester": {
       "前期": [],
       "後期": [
         { "day": "月", "period": 1, "name": "情報工学" }
       ]
     },
     "assignmentsBySemester": {
       "前期": [],
       "後期": [
         {
           "id": 1733700000000,
           "day": "月",
           "period": 1,
           "title": "第1回レポート",
           "deadline": "2026-12-20"
         }
       ]
     },
     "itemsBySemester": {
       "前期": [],
       "後期": [
         {
           "id": "1733700000000-0.12345",
           "day": "月",
           "period": 1,
           "title": "ノートPC",
           "checked": false
         }
       ]
     },
     "deadlineNotice": true,
     "lectureNotice": false
   }
   ```

2. **通知時間設定オブジェクト（`noticeSettings`）**
   ```json
   {
     "daysBefore": 1,
     "notifyTime": "09:00",
     "notifiedKeys": {
       "1733700000000:2026-12-20:1:09:00": 1733700000000
     }
   }
   ```

### 3.2 データベース構造（未確認・未実装・設計案）
> **注意**: フォルダ内にDB定義ファイルが存在しないため、**実際のDBエンジン・テーブル名・カラム名は「未確認」かつ「未実装」**である。  
> 以下は、現行JSのデータ項目と矛盾しないように正規化して定義した**データベース設計案**である。今後Flask側でDBを構築する際は、以下の項目名・型とAPIのJSONフィールドを一致させること。

| テーブル名（設計案） | 主なカラム名（設計案） | 型・制約（設計案） | 現行JSデータとの対応・備考 |
|---|---|---|---|
| `users` | `id`, `email`, `password_hash`, `current_semester`, `created_at` | `id`: PK, `email`: UNIQUE (`@chibatech.ac.jp`), `password_hash`: NOT NULL (VARCHAR(255)), `current_semester`: `'前期'`/`'後期'` | 現行の `accounts[email]` と `state.semester` に対応。**平文パスワードは保存せず、`werkzeug.security` 等で生成したパスワードハッシュのみを保存** |
| `lectures` | `id`, `user_id`, `semester`, `day`, `period`, `name` | `id`: PK, `user_id`: FK, UNIQUE(`user_id`, `semester`, `day`, `period`) | 現行 `{ day, period, name }` に対応。`semester` は `'前期'`/`'後期'`、`day` は月〜土、`period` は 1〜10 |
| `assignments` | `id`, `user_id`, `semester`, `day`, `period`, `title`, `deadline`, `is_completed`, `memo`, `created_at`, `updated_at` | `id`: PK, `user_id`: FK, `deadline`: DATE (`YYYY-MM-DD`), `is_completed`: BOOLEAN (設計案拡張), `memo`: TEXT NULL (設計案拡張) | 現行 `{ id, day, period, title, deadline }` に対応。`is_completed` と `memo` は更新API用の設計案拡張項目（未実装） |
| `items` | `id`, `user_id`, `semester`, `day`, `period`, `title`, `checked` | `id`: PK (整数またはUUID文字列), `user_id`: FK, `checked`: BOOLEAN | 現行 `{ id, day, period, title, checked }` に対応 |
| `notification_settings` | `user_id`, `deadline_notice`, `lecture_notice`, `days_before`, `notify_time` | `user_id`: PK/FK, `days_before`: INT (0〜30), `notify_time`: VARCHAR(5) (`HH:MM`) | 現行 `deadlineNotice`, `lectureNotice`, `daysBefore`, `notifyTime` に対応 |
| `notification_logs` | `id`, `user_id`, `assignment_id`, `schedule_key`, `notified_at` | `id`: PK, `user_id`: FK, `assignment_id`: FK, UNIQUE(`user_id`, `schedule_key`), `notified_at`: DATETIME/BIGINT | 現行 `notifiedKeys` のキー（`${id}:${deadline}:${daysBefore}:${notifyTime}`）と通知時刻に対応。`notified_at` は**サーバー側で現在時刻を記録** |

---

## 4. API 共通仕様（設計案・未実装）

### 4.1 接続・データ形式（設計案）
- **ベースURL（設計案）**: `http://<host>:<port>/api`（Flask開発サーバー標準例: `http://127.0.0.1:5000/api` ※実際のホスト・ポートは未確認）
- **文字コード**: `UTF-8`
- **データ形式**: `application/json`（リクエストボディを持つAPIでは `Content-Type: application/json` を指定）

### 4.2 認証方式およびCSRF対策（設計案・未実装）
現在のフロントエンドにはサーバー認証が存在しないため、Flaskでの認証実装は**未確認・未実装**である。  
本仕様書では、ブラウザで利用するFlaskベースのWebアプリケーションを前提とし、**Cookieによるセッション認証方式に統一**する（Bearerトークン認証は採用しない）。

1. **セッション発行（ログイン時）**
   - `POST /api/auth/login`（API-02）でメールアドレスとパスワードの照合に成功すると、サーバー側でセッションを生成し、`Set-Cookie` レスポンスヘッダーによりセッションCookie（例: `Set-Cookie: session=<session_id>; HttpOnly; SameSite=Lax; Path=/`、HTTPS環境では `Secure` 属性を必須付与）をブラウザへ発行する。
   - リクエストの `remember` が `true` の場合は、Flaskの永続セッション（例: `session.permanent = True` および `PERMANENT_SESSION_LIFETIME` の設定）等を用いてCookieに有効期限を設定する。`false` の場合はブラウザ終了時に失効するセッションCookieとする。
2. **セッション保持と認証検証**
   - ブラウザは受信したCookieを保持し、以降のAPIリクエスト時に自動で `Cookie: session=<session_id>` ヘッダーを送信する（フロントエンドとAPIが別オリジンの場合は `fetch(..., { credentials: "include" })` およびサーバー側のCORS設定が必要）。
   - 認証が必要なAPI（API-03 〜 API-20）では、サーバー側でリクエストのCookieに含まれるセッション情報を検証し、ログイン済みユーザーを特定する。未ログイン、セッション無効、またはセッション期限切れの場合は `401 Unauthorized` を返す。
3. **セッション破棄（ログアウト時）**
   - `POST /api/auth/logout`（API-03）では、サーバー側のセッション情報を破棄（例: `session.clear()`）し、`Set-Cookie` によってブラウザ側のセッションCookieを無効化（削除）する。
4. **CSRF（クロスサイト・リクエスト・フォージェリ）対策（設計案・未実装）**
   - Cookieによるセッション認証では、ブラウザがリクエスト時に自動でCookieを送信するため、外部サイトからの不正なリクエストを防ぐCSRF対策を講じる必要がある。
   - 本設計では以下の対策を組み合わせることを想定する（具体的なトークン発行エンドポイントやライブラリ選定は未実装・要確定事項）。
     - **Cookie属性の制限**: セッションCookieに `HttpOnly` および `SameSite=Lax`（必要に応じて `SameSite=Strict`）を設定し、JavaScriptからのCookie参照および他オリジンからの不正な状態変更送信を抑止する。
     - **CSRFトークン検証**: 状態変更を伴うHTTPメソッド（`POST` / `PUT` / `PATCH` / `DELETE`）では、サーバーが発行したCSRFトークンをリクエストヘッダー（例: `X-CSRF-Token: <csrf_token>`）で送信させ、サーバー側で検証する（検証失敗時は `403 Forbidden` / `CSRF_ERROR` を返す）。
     - **`Origin` / `Referer` ヘッダー検証**: 必要に応じて許可オリジンからのリクエストであることを確認する。

5. **認証要否の統一ルール**
   - **認証不要**: API-01（アカウント登録）、API-02（ログイン）
   - **認証必要（Cookieセッション認証）**: API-03（ログアウト）および API-04 〜 API-20 の全API

### 4.3 共通レスポンス・エラー形式（設計案）
**エラー時の共通JSON形式（設計案）**:  
すべてのエラーレスポンスは以下の統一形式で返却する。
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "入力内容が不正です。",
    "details": {
      "deadline": "YYYY-MM-DD形式で指定してください。"
    }
  }
}
```
※ `details` はバリデーションエラー等、フィールド単位の補足詳細がある場合のみ付与する。

**主なエラーコード一覧（設計案）**:

| エラーコード | 主なHTTPステータス | 説明 |
|---|---|---|
| `VALIDATION_ERROR` | `400` | 必須項目の欠落、型不正、形式エラー（メール・日付・時刻・範囲外等） |
| `UNAUTHORIZED` | `401` | 未ログイン、セッション無効または期限切れ |
| `INVALID_CREDENTIALS` | `401` | メールアドレスまたはパスワード不一致 |
| `CSRF_ERROR` | `403` | CSRFトークンの欠落または不一致（設計案） |
| `FORBIDDEN` | `403` | 他ユーザー所有リソースへのアクセス拒否 |
| `NOT_FOUND` | `404` | 指定された課題・講義・持ち物が存在しない |
| `ACCOUNT_ALREADY_EXISTS` | `409` | 既に登録済みのメールアドレスでのアカウント登録 |
| `LECTURE_NOT_FOUND` | `422` | 指定の学期・曜日・時限に講義が未登録の状態で課題・持ち物を登録しようとした場合 |
| `INTERNAL_SERVER_ERROR` | `500` | サーバー内部エラー・DB接続エラー等 |

**主なHTTPステータスコード一覧**:

| ステータスコード | 意味 | 主な発生条件 |
|---|---|---|
| `200 OK` | 成功 | 取得（GET）、既存データの更新（PUT/PATCH）、削除（DELETE）、ログイン・ログアウト成功、既記録済み通知の再通知記録 |
| `201 Created` | 作成成功 | ユーザー登録、課題登録、**講義新規登録（PUT）**、持ち物登録、通知済み履歴の新規記録の成功 |
| `400 Bad Request` | リクエスト不正 | JSON構文エラー、必須項目欠落、入力形式エラー（ドメイン制約・文字数・日付形式・学期/曜日/時限不正等） |
| `401 Unauthorized` | 認証エラー | 未ログイン状態でのアクセス、セッション無効・期限切れ、メールアドレス・パスワード不一致 |
| `403 Forbidden` | 権限／CSRFエラー | 他ユーザー所有の課題・講義・持ち物へのアクセス、CSRFトークン検証失敗（設計案） |
| `404 Not Found` | 対象なし | 指定された `assignment_id` / `item_id` / `(semester, day, period)` の講義が存在しない |
| `409 Conflict` | 競合 | 既に登録済みのメールアドレスでのアカウント登録 |
| `422 Unprocessable Entity` | 業務ルール違反 | 講義が未登録の学期・曜日・時限に対する課題／持ち物の登録 |
| `500 Internal Server Error` | サーバー内部エラー | サーバー側の予期せぬ例外・DB接続エラー等 |

### 4.4 入力バリデーションルール（確認済み仕様に基づく整理）
ソースコード（`index.html`, `schedule.js`, `notification-time.js`）から確認できたルールは以下の通りである。

| 項目名 | ルール・制約 | 確認元 |
|---|---|---|
| `email` | 前後空白トリム・小文字化、`/^[^@\s]+@chibatech\.ac\.jp$/i` に一致すること | `schedule.js` L7, L655, L661 |
| `password` | 12文字以上（登録時は確認用パスワードと一致すること） | `index.html` L45, `schedule.js` L666-674 |
| `semester` | `"前期"` または `"後期"` のいずれか | `index.html` L73, `schedule.js` L183, L192 |
| `day` | `"月"`, `"火"`, `"水"`, `"木"`, `"金"`, `"土"` のいずれか | `schedule.js` L3 |
| `period` | `1` 〜 `10` の整数 | `schedule.js` L272 |
| `title` / `name` | 前後空白トリム後、空文字でないこと（最大文字数は**未確認**・設計案ではDBに合わせて100〜255文字程度を想定） | `schedule.js` L334-339, L412-415, L445-446 |
| `deadline` | `YYYY-MM-DD` 形式の有効な日付文字列（`input type="date"` および `/^\d{4}-\d{2}-\d{2}$/`） | `index.html` L124, `notification-time.js` L196 |
| `daysBefore` | `0` 〜 `30` の整数（UI上の選択肢は `0, 1, 2, 3, 5, 7`） | `notification-time.js` L109-110, `index.html`動的生成部 |
| `notifyTime` | `HH:MM` 形式（`/^\d{2}:\d{2}$/`） | `notification-time.js` L112 |

### 4.5 パスワードの保存・照合方針（設計案・未実装）
現行のクライアント側実装ではパスワードから導出した鍵で `localStorage` を暗号化しているが、サーバー側へ移行するWeb API設計では、パスワードの安全性確保のため以下を必須仕様とする。

1. **平文保存の禁止**: サーバー側データベースおよびログ等にパスワードを平文で保存・記録してはならない。
2. **安全なハッシュ化保存**: アカウント登録時（API-01）は、`werkzeug.security.generate_password_hash`（scrypt または PBKDF2 等）や `bcrypt` などのソルト付きかつ十分な計算コストを持つパスワードハッシュ関数を用いてハッシュ値を生成し、`users.password_hash` カラムに保存する。
3. **ハッシュ照合による認証**: ログイン時（API-02）は、入力された平文パスワードとDBに保存された `users.password_hash` を `werkzeug.security.check_password_hash` 等で照合する。
4. **レスポンスへの非出力**: ユーザー情報を返すいずれのAPI（API-01, API-02, API-04 等）においても、`password` および `password_hash` をレスポンスJSONに含めてはならない。

---

## 5. Web API 詳細仕様（すべて設計案・未実装）

> **注意**: 本章に記載するすべてのAPIは、現時点では**未実装の設計案**である。また、状態変更を行うAPI（`POST` / `PUT` / `PATCH` / `DELETE`）においてCSRFトークン検証を有効化する場合は、設計案として `X-CSRF-Token: <csrf_token>` ヘッダーを付与する想定とする（認証不要な API-01 / API-02 へのCSRFトークン適用有無は実装時のFlask設定により決定）。

---

### 5.1 認証 API

#### API-01: アカウント登録（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: アカウント登録API。大学メールアドレスとパスワードを用いて新規ユーザーアカウントを作成し、初期設定（デフォルト講義・初期通知設定）を登録する。パスワードはサーバー側で安全なパスワードハッシュ（`werkzeug.security.generate_password_hash` 等）に変換してDBに保存し、平文では保存しない。
- **認証**: 不要
- **エンドポイント（URL）**: `/api/auth/register`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
- **リクエストパラメータ・JSON形式**:
  - パス / クエリパラメータ: なし
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `email` | string | 必須 | 大学メールアドレス（前後空白トリム・小文字化、`@chibatech.ac.jp` のみ許可） |
| `password` | string | 必須 | パスワード（12文字以上。サーバー側でハッシュ化して保存） |
| `passwordConfirm` | string | 必須（設計案） | 確認用パスワード（`password` と一致すること） |

- **レスポンスのJSON形式**:
  - 成功時（`201 Created`）: ※`user` に `password` および `password_hash` は含めない。

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | 登録完了メッセージ |
| `user` | object | 作成されたユーザー情報 |
| `user.id` | integer | ユーザーID |
| `user.email` | string | 登録された大学メールアドレス |
| `user.currentSemester` | string | 初期選択学期（`"後期"`） |

- **HTTPステータスコード**: `201 Created`, `400 Bad Request`, `409 Conflict`, `500 Internal Server Error`
- **エラー時の処理**:
  - `@chibatech.ac.jp` 以外: `400 Bad Request`（`"大学メール（@chibatech.ac.jp）のみ登録できます。"`）
  - パスワード12文字未満／不一致: `400 Bad Request`
  - メールアドレス重複: `409 Conflict`（`"このアカウントはすでに登録されています。"`）
  - フロントエンド側は返却された `error.message` を `#auth-message` に表示する想定。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "email": "s23c1000@chibatech.ac.jp",
      "password": "mySecurePassword123",
      "passwordConfirm": "mySecurePassword123"
    }
    ```
  - レスポンス（`201 Created`）:
    ```json
    {
      "message": "登録しました。ログインしてください。",
      "user": {
        "id": 1,
        "email": "s23c1000@chibatech.ac.jp",
        "currentSemester": "後期"
      }
    }
    ```
  - エラーレスポンス例（`409 Conflict`）:
    ```json
    {
      "error": {
        "code": "ACCOUNT_ALREADY_EXISTS",
        "message": "このアカウントはすでに登録されています。"
      }
    }
    ```

---

#### API-02: ログイン（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: ログインAPI。入力されたメールアドレスとパスワードをDB上の保存済みパスワードハッシュ（`password_hash`）と照合して認証を行い、成功時にサーバー側でセッションを発行して `Set-Cookie` ヘッダーによりブラウザへセッションCookieを返却する。
- **認証**: 不要
- **エンドポイント（URL）**: `/api/auth/login`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
- **リクエストパラメータ・JSON形式**:
  - パス / クエリパラメータ: なし
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `email` | string | 必須 | `@chibatech.ac.jp` 形式 |
| `password` | string | 必須 | パスワード（サーバー側で保存済みハッシュ値と照合） |
| `remember` | boolean | 任意 | ログイン状態保持フラグ（`#remember-login` に対応、初期値 `false`） |

- **レスポンスヘッダー（成功時・設計案）**:
  - `Set-Cookie: session=<session_id>; HttpOnly; SameSite=Lax; Path=/`（HTTPS環境では `Secure` を付与。`remember: true` の場合は `Max-Age` / `Expires` を設定した永続セッションCookieとする）
- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）: ※`password` および `password_hash` は含めない。またCookieセッション認証に統一したためトークン文字列は返却しない。

| フィールド名 | 型 | 説明 |
|---|---|---|
| `user` | object | ログインユーザー情報 |
| `user.id` | integer | ユーザーID |
| `user.email` | string | 大学メールアドレス |
| `user.currentSemester` | string | 現在選択中の学期（`"前期"` / `"後期"`） |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**:
  - ドメイン外メール・入力不足: `400 Bad Request`
  - ユーザー未登録またはパスワードハッシュ照合不一致: `401 Unauthorized`（アカウント存在有無の推測を防ぐため、`"メールアドレスまたはパスワードが違います。"` に統一する設計を推奨）

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "email": "s23c1000@chibatech.ac.jp",
      "password": "mySecurePassword123",
      "remember": true
    }
    ```
  - レスポンスヘッダー（例）:
    ```http
    Set-Cookie: session=eyJ1c2VyX2lkIjoxfQ...; HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000
    ```
  - レスポンスボディ（`200 OK`）:
    ```json
    {
      "user": {
        "id": 1,
        "email": "s23c1000@chibatech.ac.jp",
        "currentSemester": "後期"
      }
    }
    ```
  - エラーレスポンス例（`401 Unauthorized`）:
    ```json
    {
      "error": {
        "code": "INVALID_CREDENTIALS",
        "message": "メールアドレスまたはパスワードが違います。"
      }
    }
    ```

---

#### API-03: ログアウト（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: ログアウトAPI。Cookieに含まれるセッション情報を検証したうえで、サーバー側のログインセッションを破棄し、ブラウザのセッションCookieを無効化する。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/auth/logout`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ: なし
- **レスポンスヘッダー（成功時・設計案）**:
  - `Set-Cookie: session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0`（ブラウザ側のセッションCookieを削除）
- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | ログアウト完了メッセージ |

- **HTTPステータスコード**: `200 OK`, `401 Unauthorized`, `403 Forbidden`, `500 Internal Server Error`
- **エラー時の処理**:
  - セッション無効・未認証時は `401 Unauthorized` を返す（フロントエンド側は `200` / `401` いずれの場合もローカル表示状態をクリアしてログイン画面 `#auth-page` へ遷移させる想定）。
  - CSRFトークン検証失敗時は `403 Forbidden` を返す。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `POST /api/auth/logout`（ボディなし、Cookie自動送信）
  - レスポンス（`200 OK`）:
    ```json
    {
      "message": "ログアウトしました。"
    }
    ```
  - エラーレスポンス例（`401 Unauthorized`）:
    ```json
    {
      "error": {
        "code": "UNAUTHORIZED",
        "message": "ログインが必要です。"
      }
    }
    ```

---

#### API-04: ログイン状態・ユーザー情報取得（新規設計API・設計案・未実装）
- **API名と目的**: 認証ユーザー情報取得API。ページ再読み込み時等にCookieのセッション情報を検証し、現在ログイン中のユーザー情報と選択中学期を取得する（現行 `initializeApp()` の自動ログイン処理に相当）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/auth/me`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**: なし
- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）: ※`password` および `password_hash` は含めない。

| フィールド名 | 型 | 説明 |
|---|---|---|
| `user` | object | ログイン中ユーザー情報 |
| `user.id` | integer | ユーザーID |
| `user.email` | string | 大学メールアドレス |
| `user.currentSemester` | string | 選択中の学期（`"前期"` / `"後期"`） |

- **HTTPステータスコード**: `200 OK`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**:
  - セッション切れ・未認証時は `401 Unauthorized` を返し、フロントエンドはログイン画面（`#auth-page`）を表示する。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/auth/me`
  - レスポンス（`200 OK`）:
    ```json
    {
      "user": {
        "id": 1,
        "email": "s23c1000@chibatech.ac.jp",
        "currentSemester": "後期"
      }
    }
    ```
  - エラーレスポンス例（`401 Unauthorized`）:
    ```json
    {
      "error": {
        "code": "UNAUTHORIZED",
        "message": "セッションが無効または期限切れです。"
      }
    }
    ```

---

### 5.2 課題（提出物）管理 API【中核機能】

#### API-05: 課題（提出物）一覧取得（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 課題一覧取得API。指定された学期（および任意の曜日・時限・ステータス）に該当する課題一覧を提出期限の昇順で取得する（現行の `showAllAssignments` および `showLectureAssignments` に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/assignments`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**:
  - クエリパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `semester` | string | 任意 | `"前期"` または `"後期"`（省略時はユーザーの `currentSemester` を使用・設計案） |
| `day` | string | 任意 | `"月"` 〜 `"土"`（講義詳細画面での絞り込み用） |
| `period` | integer | 任意 | `1` 〜 `10`（`day` と併用して特定コマの課題を取得） |
| `isCompleted` | boolean | 任意 | 提出済みフィルタ（設計案拡張項目：`true` / `false`） |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `semester` | string | 対象学期 |
| `assignments` | array[object] | 課題オブジェクトの配列（`deadline` 昇順） |
| `assignments[].id` | integer | 課題ID（DB自動採番IDを想定・設計案。現行JSでは `Date.now()` の数値） |
| `assignments[].day` | string | 曜日（`"月"` 〜 `"土"`） |
| `assignments[].period` | integer | 時限（`1` 〜 `10`） |
| `assignments[].lectureName` | string | 紐づく講義名（設計案：JOINして返却。未設定時は `"授業名未設定"` 相当） |
| `assignments[].title` | string | 提出物の名前 |
| `assignments[].deadline` | string | 提出期限（`YYYY-MM-DD`） |
| `assignments[].isCompleted` | boolean | 提出完了フラグ（**設計案拡張**：現行JSには未実装） |
| `assignments[].memo` | string \| null | 補足メモ（**設計案拡張**：現行JSには未実装） |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**:
  - `semester`, `day`, `period`, `isCompleted` に不正値が渡された場合は `400 Bad Request`。
  - 未ログイン・セッション切れ時は `401 Unauthorized`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/assignments?semester=後期`（URLエンコード例: `GET /api/assignments?semester=%E5%BE%8C%E6%9C%9F`）
  - レスポンス（`200 OK`）:
    ```json
    {
      "semester": "後期",
      "assignments": [
        {
          "id": 1733700000000,
          "day": "月",
          "period": 1,
          "lectureName": "情報工学",
          "title": "第3回演習レポート",
          "deadline": "2026-12-20",
          "isCompleted": false,
          "memo": null
        },
        {
          "id": 1733700100000,
          "day": "水",
          "period": 1,
          "lectureName": "データベース",
          "title": "ER図作成課題",
          "deadline": "2026-12-25",
          "isCompleted": true,
          "memo": "提出完了"
        }
      ]
    }
    ```

---

#### API-06: 課題（提出物）詳細取得（新規設計API・設計案・未実装）
- **API名と目的**: 課題詳細取得API。課題IDを指定して1件の課題詳細情報を取得する（編集画面表示や詳細モーダル実装時を想定した新規設計・UI含め未実装）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/assignments/<assignment_id>`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**:
  - パスパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `assignment_id` | integer | 必須 | 取得対象の課題ID |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `assignment` | object | 課題詳細オブジェクト |
| `assignment.id` | integer | 課題ID |
| `assignment.semester` | string | 対象学期（`"前期"` / `"後期"`） |
| `assignment.day` | string | 曜日（`"月"` 〜 `"土"`） |
| `assignment.period` | integer | 時限（`1` 〜 `10`） |
| `assignment.lectureName` | string | 紐づく講義名 |
| `assignment.title` | string | 提出物の名前 |
| `assignment.deadline` | string | 提出期限（`YYYY-MM-DD`） |
| `assignment.isCompleted` | boolean | 提出完了フラグ（設計案拡張） |
| `assignment.memo` | string \| null | 補足メモ（設計案拡張） |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - `assignment_id` の形式不正時は `400 Bad Request`。
  - 未ログイン時は `401 Unauthorized`。
  - 他ユーザーのデータの場合は `403 Forbidden`（または存在秘匿のため `404 Not Found`）。
  - 該当IDが存在しない場合は `404 Not Found`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/assignments/1733700000000`
  - レスポンス（`200 OK`）:
    ```json
    {
      "assignment": {
        "id": 1733700000000,
        "semester": "後期",
        "day": "月",
        "period": 1,
        "lectureName": "情報工学",
        "title": "第3回演習レポート",
        "deadline": "2026-12-20",
        "isCompleted": false,
        "memo": "PDF形式でLMSに提出"
      }
    }
    ```

---

#### API-07: 課題（提出物）登録（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 課題登録API。選択した学期・曜日・時限の講義に紐づけて新しい提出物を登録する（現行 `schedule.js` の `#assignment-form` submit処理に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/assignments`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `semester` | string | 必須 | `"前期"` または `"後期"` |
| `day` | string | 必須 | `"月"` 〜 `"土"` |
| `period` | integer | 必須 | `1` 〜 `10` |
| `title` | string | 必須 | 提出物の名前（空白のみ不可） |
| `deadline` | string | 必須 | 提出期限（`YYYY-MM-DD` 形式の有効な日付） |
| `memo` | string | 任意（設計案） | 補足メモ（現行JSには未実装） |

- **レスポンスのJSON形式**:
  - 成功時（`201 Created`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `assignment` | object | 登録された課題オブジェクト |
| `assignment.id` | integer | サーバー採番された課題ID |
| `assignment.semester` | string | 対象学期 |
| `assignment.day` | string | 曜日 |
| `assignment.period` | integer | 時限 |
| `assignment.lectureName` | string | 紐づく講義名 |
| `assignment.title` | string | 提出物の名前 |
| `assignment.deadline` | string | 提出期限（`YYYY-MM-DD`） |
| `assignment.isCompleted` | boolean | 提出完了フラグ（初期値 `false`・設計案拡張） |
| `assignment.memo` | string \| null | 補足メモ（設計案拡張） |

- **HTTPステータスコード**: `201 Created`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `422 Unprocessable Entity`, `500 Internal Server Error`
- **エラー時の処理**:
  - `title` 空文字、`deadline` 形式不正、`day`/`period`/`semester` 不正: `400 Bad Request`
  - 未ログイン時は `401 Unauthorized`、CSRF検証失敗時は `403 Forbidden`。
  - 指定した `(semester, day, period)` に講義が未登録の場合: `422 Unprocessable Entity`（現行メッセージ `"先にこの曜日・時限の授業を登録してください。"` に相当）

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "semester": "後期",
      "day": "水",
      "period": 1,
      "title": "正規化レポート",
      "deadline": "2026-12-28"
    }
    ```
  - レスポンス（`201 Created`）:
    ```json
    {
      "assignment": {
        "id": 1734000000001,
        "semester": "後期",
        "day": "水",
        "period": 1,
        "lectureName": "データベース",
        "title": "正規化レポート",
        "deadline": "2026-12-28",
        "isCompleted": false,
        "memo": null
      }
    }
    ```
  - エラーレスポンス例（`422 Unprocessable Entity`）:
    ```json
    {
      "error": {
        "code": "LECTURE_NOT_FOUND",
        "message": "先にこの曜日・時限の授業を登録してください。"
      }
    }
    ```

---

#### API-08: 課題（提出物）更新（新規設計API・設計案・未実装）
- **API名と目的**: 課題更新API。登録済みの課題について、課題名・提出期限・提出完了状態・メモなどを部分更新する。  
  ※ **現行の `schedule.js` / `index.html` には課題の編集・完了チェック機能は未実装であるため、本APIはUI含め新規設計（設計案・未実装）である。**
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/assignments/<assignment_id>`
- **HTTPメソッド**: `PATCH`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - パスパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `assignment_id` | integer | 必須 | 更新対象の課題ID |

  - リクエストボディ（JSON、更新したい項目を1つ以上指定）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `title` | string | 任意 | 更新後の提出物名（空文字不可） |
| `deadline` | string | 任意 | 更新後の提出期限（`YYYY-MM-DD` 形式） |
| `isCompleted` | boolean | 任意 | 提出完了フラグ（`true`: 提出済み / `false`: 未提出） |
| `memo` | string \| null | 任意 | 補足メモ |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）: 更新後の課題オブジェクト（`assignment`: `id`, `semester`, `day`, `period`, `lectureName`, `title`, `deadline`, `isCompleted`, `memo`）
- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - 更新対象フィールドが1つも指定されていない、または `title` が空文字・`deadline` が形式不正の場合: `400 Bad Request`
  - 未ログイン時は `401 Unauthorized`、他ユーザー所有またはCSRF検証失敗時は `403 Forbidden`。
  - 対象IDが存在しない場合: `404 Not Found`

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `PATCH /api/assignments/1734000000001`
    ```json
    {
      "deadline": "2026-12-30",
      "isCompleted": true
    }
    ```
  - レスポンス（`200 OK`）:
    ```json
    {
      "assignment": {
        "id": 1734000000001,
        "semester": "後期",
        "day": "水",
        "period": 1,
        "lectureName": "データベース",
        "title": "正規化レポート",
        "deadline": "2026-12-30",
        "isCompleted": true,
        "memo": null
      }
    }
    ```

---

#### API-09: 課題（提出物）削除（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 課題削除API。指定した課題IDの提出物を削除する（現行 `schedule.js` の講義別一覧・全提出物一覧の「削除」ボタンに対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/assignments/<assignment_id>`
- **HTTPメソッド**: `DELETE`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - パスパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `assignment_id` | integer | 必須 | 削除対象の課題ID |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | 削除完了メッセージ |
| `deletedId` | integer | 削除された課題ID |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - 対象課題が存在しない場合は `404 Not Found`。
  - 他ユーザー所有またはCSRF検証失敗時は `403 Forbidden`。
  - 削除成功後、紐づく `notification_logs`（通知済み履歴）も併せてクリーンアップする（現行 `pruneNotifiedKeys()` の動作に整合）。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `DELETE /api/assignments/1734000000001`
  - レスポンス（`200 OK`）:
    ```json
    {
      "message": "提出物を削除しました。",
      "deletedId": 1734000000001
    }
    ```

---

### 5.3 講義（時間割）管理 API

#### API-10: 講義一覧取得（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 講義一覧取得API。指定学期の時間割に登録されている講義一覧を取得する（現行 `showTimetable()` および `switchSemester()` に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/lectures`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**:
  - クエリパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `semester` | string | 任意 | `"前期"` または `"後期"`（省略時はユーザーの `currentSemester` を使用・設計案） |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `semester` | string | 対象学期 |
| `lectures` | array[object] | 講義オブジェクトの配列 |
| `lectures[].day` | string | 曜日（`"月"` 〜 `"土"`） |
| `lectures[].period` | integer | 時限（`1` 〜 `10`） |
| `lectures[].name` | string | 講義名 |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**: `semester` が `"前期"` / `"後期"` 以外の場合は `400 Bad Request`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/lectures?semester=後期`（URLエンコード例: `GET /api/lectures?semester=%E5%BE%8C%E6%9C%9F`）
  - レスポンス（`200 OK`）:
    ```json
    {
      "semester": "後期",
      "lectures": [
        { "day": "月", "period": 1, "name": "情報工学" },
        { "day": "月", "period": 3, "name": "プログラミング" }
      ]
    }
    ```

---

#### API-11: 講義登録・変更（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 講義登録・変更API。指定した学期・曜日・時限に講義名を新規登録または上書き更新する（現行 `#lecture-save` に対応）。対象コマに講義が存在しない場合は新規登録（`201 Created`）、既に存在する場合は講義名の更新（`200 OK`）として処理する。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/lectures`
- **HTTPメソッド**: `PUT`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - パス / クエリパラメータ: なし
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `semester` | string | 必須 | `"前期"` または `"後期"` |
| `day` | string | 必須 | `"月"` 〜 `"土"` |
| `period` | integer | 必須 | `1` 〜 `10` の整数 |
| `name` | string | 必須 | 講義名（前後空白トリム後、空文字不可） |

- **レスポンスのJSON形式**:
  - 成功時（新規登録: `201 Created` / 既存データ更新: `200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | 処理結果メッセージ（登録または更新） |
| `lecture` | object | 登録・更新後の講義オブジェクト |
| `lecture.semester` | string | 対象学期 |
| `lecture.day` | string | 曜日 |
| `lecture.period` | integer | 時限 |
| `lecture.name` | string | 講義名 |

- **HTTPステータスコード**: `200 OK`（既存更新時）, `201 Created`（新規登録時）, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `500 Internal Server Error`
- **エラー時の処理**:
  - `semester` / `day` / `period` 欠落または不正値、`name` が空文字の場合は `400 Bad Request`（現行メッセージ `"講義名を入力してください。"` に対応）。
  - 未ログイン時は `401 Unauthorized`、CSRF検証失敗時は `403 Forbidden`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "semester": "後期",
      "day": "火",
      "period": 1,
      "name": "ソフトウェア工学"
    }
    ```
  - レスポンス例1：新規登録の場合（`201 Created`）
    ```json
    {
      "message": "講義名を登録しました。",
      "lecture": {
        "semester": "後期",
        "day": "火",
        "period": 1,
        "name": "ソフトウェア工学"
      }
    }
    ```
  - レスポンス例2：既存データの更新の場合（`200 OK`）
    ```json
    {
      "message": "講義名を更新しました。",
      "lecture": {
        "semester": "後期",
        "day": "火",
        "period": 1,
        "name": "ソフトウェア工学応用"
      }
    }
    ```
  - エラーレスポンス例（`400 Bad Request`）:
    ```json
    {
      "error": {
        "code": "VALIDATION_ERROR",
        "message": "講義名を入力してください。",
        "details": {
          "name": "空文字は指定できません。"
        }
      }
    }
    ```

---

#### API-12: 講義削除（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 講義削除API。指定した学期・曜日・時限の講義を削除し、**現行仕様に従い、同一学期・同一曜日・同一時限に紐づく提出物および持ち物も同時に削除する**（現行 `#lecture-delete` に対応）。  
  ※ `semester`・`day`・`period` の3項目すべてを必須指定とすることで、**異なる学期（例：前期と後期）の同じ曜日・時限にある講義・課題・持ち物を誤って削除しない**仕様とする。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/lectures`
- **HTTPメソッド**: `DELETE`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - クエリパラメータ（すべて**必須**）:

| パラメータ名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `semester` | string | **必須** | 削除対象の学期（`"前期"` または `"後期"`）。省略不可 |
| `day` | string | **必須** | 削除対象の曜日（`"月"` 〜 `"土"`）。省略不可 |
| `period` | integer | **必須** | 削除対象の時限（`1` 〜 `10` の整数）。省略不可 |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | 削除完了メッセージ |
| `deletedLecture` | object | 削除された講義の情報（`semester`, `day`, `period`, `name`） |
| `deletedAssignmentsCount` | integer | 同一学期・曜日・時限から連動削除された課題件数 |
| `deletedItemsCount` | integer | 同一学期・曜日・時限から連動削除された持ち物件数 |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - `semester` / `day` / `period` のいずれかが欠落している、または不正値の場合は `400 Bad Request`。
  - 指定された `(user_id, semester, day, period)` に一致する講義が存在しない場合は `404 Not Found`。
  - 未ログイン時は `401 Unauthorized`、CSRF検証失敗時は `403 Forbidden`。
  - 連動削除された提出物に紐づく `notification_logs` も同時に削除する。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `DELETE /api/lectures?semester=後期&day=火&period=1`（URLエンコード例: `DELETE /api/lectures?semester=%E5%BE%8C%E6%9C%9F&day=%E7%81%AB&period=1`）
  - レスポンス（`200 OK`）:
    ```json
    {
      "message": "講義を削除しました。",
      "deletedLecture": {
        "semester": "後期",
        "day": "火",
        "period": 1,
        "name": "ソフトウェア工学"
      },
      "deletedAssignmentsCount": 2,
      "deletedItemsCount": 1
    }
    ```
  - エラーレスポンス例（`400 Bad Request`：必須パラメータ欠落）:
    ```json
    {
      "error": {
        "code": "VALIDATION_ERROR",
        "message": "学期・曜日・時限をすべて指定してください。",
        "details": {
          "semester": "必須項目です。"
        }
      }
    }
    ```
  - エラーレスポンス例（`404 Not Found`）:
    ```json
    {
      "error": {
        "code": "NOT_FOUND",
        "message": "指定された学期・曜日・時限の講義が見つかりません。"
      }
    }
    ```

---

#### API-13: 時間割一括インポート反映（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 時間割一括反映API。クライアント側でExcel（`.xlsx`/`.xls`）から抽出した前期・後期の講義データを一括で置き換える（現行 `#import-apply` に対応。**既存の提出物および持ち物データは削除せず保持する**）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/lectures/import`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `lecturesBySemester` | object | 必須 | `"前期"` および `"後期"` キーを持つオブジェクト |
| `lecturesBySemester.前期` | array[object] | 必須 | 前期講義の配列（各要素は `day`, `period`, `name` を持つ） |
| `lecturesBySemester.後期` | array[object] | 必須 | 後期講義の配列（各要素は `day`, `period`, `name` を持つ） |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | インポート完了メッセージ |
| `counts` | object | 反映後の講義件数サマリー（`前期`, `後期`） |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `500 Internal Server Error`
- **エラー時の処理**: `"前期"` または `"後期"` のデータ形式不正・曜日/時限範囲外・同一コマ重複等を含む場合はトランザクションをロールバックし `400 Bad Request`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "lecturesBySemester": {
        "前期": [
          { "day": "月", "period": 1, "name": "データ構造とアルゴリズム" }
        ],
        "後期": [
          { "day": "水", "period": 1, "name": "データベース" }
        ]
      }
    }
    ```
  - レスポンス（`200 OK`）:
    ```json
    {
      "message": "インポートを反映しました。",
      "counts": {
        "前期": 1,
        "後期": 1
      }
    }
    ```

---

### 5.4 持ち物管理 API

#### API-14: 持ち物一覧取得（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 持ち物一覧取得API。指定学期（または特定の曜日・時限）の持ち物一覧を曜日・時限順で取得する（現行 `showAllItems`, `showLectureItems` に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/items`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**:
  - クエリパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `semester` | string | 任意 | `"前期"` または `"後期"`（省略時はユーザーの `currentSemester` を使用・設計案） |
| `day` | string | 任意 | `"月"` 〜 `"土"` |
| `period` | integer | 任意 | `1` 〜 `10` |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `semester` | string | 対象学期 |
| `items` | array[object] | 持ち物オブジェクトの配列 |
| `items[].id` | string \| integer | 持ち物ID（現行JSは文字列 `${Date.now()}-${Math.random()}`、DB移行時は整数またはUUID文字列・設計案） |
| `items[].day` | string | 曜日（`"月"` 〜 `"土"`） |
| `items[].period` | integer | 時限（`1` 〜 `10`） |
| `items[].lectureName` | string | 紐づく講義名（設計案：JOINして返却） |
| `items[].title` | string | 持ち物名 |
| `items[].checked` | boolean | 準備済みフラグ |

- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**: クエリパラメータ不正時は `400 Bad Request`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/items?semester=後期`（URLエンコード例: `GET /api/items?semester=%E5%BE%8C%E6%9C%9F`）
  - レスポンス（`200 OK`）:
    ```json
    {
      "semester": "後期",
      "items": [
        {
          "id": "1733700000000-0.12345",
          "day": "月",
          "period": 1,
          "lectureName": "情報工学",
          "title": "関数電卓",
          "checked": false
        }
      ]
    }
    ```

---

#### API-15: 持ち物登録（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 持ち物登録API。指定した講義（学期・曜日・時限）に持ち物を追加する（現行 `#item-form` submit処理に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/items`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `semester` | string | 必須 | `"前期"` または `"後期"` |
| `day` | string | 必須 | `"月"` 〜 `"土"` |
| `period` | integer | 必須 | `1` 〜 `10` |
| `title` | string | 必須 | 持ち物名（空白のみ不可） |

- **レスポンスのJSON形式**:
  - 成功時（`201 Created`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `item` | object | 登録された持ち物オブジェクト（`id`, `semester`, `day`, `period`, `lectureName`, `title`, `checked`） |

- **HTTPステータスコード**: `201 Created`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `422 Unprocessable Entity`, `500 Internal Server Error`
- **エラー時の処理**:
  - パラメータ不足または `title` 空文字: `400 Bad Request`
  - 講義未登録のコマへの追加: `422 Unprocessable Entity`（`"先にこの曜日・時限の授業を登録してください。"`）

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "semester": "後期",
      "day": "月",
      "period": 1,
      "title": "関数電卓"
    }
    ```
  - レスポンス（`201 Created`）:
    ```json
    {
      "item": {
        "id": "1734000000010-0.5512",
        "semester": "後期",
        "day": "月",
        "period": 1,
        "lectureName": "情報工学",
        "title": "関数電卓",
        "checked": false
      }
    }
    ```

---

#### API-16: 持ち物更新（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 持ち物更新API。持ち物の準備済み状態（`checked`）を切り替える（現行チェックボックス `change` イベントに対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/items/<item_id>`
- **HTTPメソッド**: `PATCH`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - パスパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `item_id` | string \| integer | 必須 | 更新対象の持ち物ID |

  - リクエストボディ（JSON、少なくとも1項目を指定）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `checked` | boolean | 任意 | 準備済み状態（`true` / `false`） |
| `title` | string | 任意（設計案） | 持ち物名（空文字不可。現行UIは `checked` 変更のみ実装） |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）: 更新後の持ち物オブジェクト（`item`）
- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - 更新フィールド未指定・型不正時は `400 Bad Request`。
  - 該当 `item_id` が存在しない場合は `404 Not Found`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `PATCH /api/items/1734000000010-0.5512`
    ```json
    {
      "checked": true
    }
    ```
  - レスポンス（`200 OK`）:
    ```json
    {
      "item": {
        "id": "1734000000010-0.5512",
        "semester": "後期",
        "day": "月",
        "period": 1,
        "lectureName": "情報工学",
        "title": "関数電卓",
        "checked": true
      }
    }
    ```

---

#### API-17: 持ち物削除（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 持ち物削除API。指定した持ち物を削除する。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/items/<item_id>`
- **HTTPメソッド**: `DELETE`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - パスパラメータ:

| パラメータ名 | 型 | 必須 | 説明 |
|---|---|---|---|
| `item_id` | string \| integer | 必須 | 削除対象の持ち物ID |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `message` | string | 削除完了メッセージ |
| `deletedId` | string \| integer | 削除された持ち物ID |

- **HTTPステータスコード**: `200 OK`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**: 該当 `item_id` が存在しない場合は `404 Not Found`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `DELETE /api/items/1734000000010-0.5512`
  - レスポンス（`200 OK`）:
    ```json
    {
      "message": "持ち物を削除しました。",
      "deletedId": "1734000000010-0.5512"
    }
    ```

---

### 5.5 通知設定 API

#### API-18: 通知設定取得（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 通知設定取得API。ユーザーの提出期限通知・講義開始通知のON/OFF、通知日時設定、通知済みキー一覧を取得する（現行 `loadAppData` + `loadNoticeSettingsForCurrentUser` に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/notifications/settings`
- **HTTPメソッド**: `GET`
- **リクエストヘッダー**:
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
- **リクエストパラメータ・JSON形式**: なし
- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `deadlineNotice` | boolean | 提出期限の通知有効フラグ（初期値 `true`） |
| `lectureNotice` | boolean | 講義開始の通知有効フラグ（初期値 `false`。※実通知機能はUI注記通り未実装） |
| `daysBefore` | integer | 提出期限の何日前に通知するか（`0` 〜 `30`、初期値 `1`） |
| `notifyTime` | string | 通知時刻（`HH:MM`、初期値 `"09:00"`） |
| `notifiedKeys` | object | 通知済み判定キーとサーバーが記録した通知日時（UNIXタイムスタンプms）のマップ |

- **HTTPステータスコード**: `200 OK`, `401 Unauthorized`, `500 Internal Server Error`
- **エラー時の処理**: 未認証時は `401 Unauthorized`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト: `GET /api/notifications/settings`
  - レスポンス（`200 OK`）:
    ```json
    {
      "deadlineNotice": true,
      "lectureNotice": false,
      "daysBefore": 1,
      "notifyTime": "09:00",
      "notifiedKeys": {
        "1733700000000:2026-12-20:1:09:00": 1734566400000
      }
    }
    ```

---

#### API-19: 通知設定更新（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 通知設定更新API。通知ON/OFFや通知日数・通知時刻を更新する（現行 `#deadline-notice`, `#lecture-notice`, `#deadline-days-before`, `#deadline-notify-time` の変更処理に対応）。
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/notifications/settings`
- **HTTPメソッド**: `PUT`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ（JSON）:

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `deadlineNotice` | boolean | 必須 | 提出期限通知ON/OFF |
| `lectureNotice` | boolean | 必須 | 講義開始通知ON/OFF |
| `daysBefore` | integer | 必須 | `0` 〜 `30` の整数 |
| `notifyTime` | string | 必須 | `HH:MM` 形式 |

- **レスポンスのJSON形式**:
  - 成功時（`200 OK`）: 更新後の通知設定オブジェクト（API-18と同形式：`deadlineNotice`, `lectureNotice`, `daysBefore`, `notifyTime`, `notifiedKeys`）
- **HTTPステータスコード**: `200 OK`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `500 Internal Server Error`
- **エラー時の処理**: `daysBefore` が `0〜30` の整数でない場合、または `notifyTime` が `HH:MM` 形式でない場合等は `400 Bad Request`。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "deadlineNotice": true,
      "lectureNotice": false,
      "daysBefore": 3,
      "notifyTime": "08:30"
    }
    ```
  - レスポンス（`200 OK`）:
    ```json
    {
      "deadlineNotice": true,
      "lectureNotice": false,
      "daysBefore": 3,
      "notifyTime": "08:30",
      "notifiedKeys": {}
    }
    ```

---

#### API-20: 通知済み状態記録（クライアント実装済み機能のAPI化・設計案・未実装）
- **API名と目的**: 通知送信・通知済み記録API。ブラウザ上で提出期限通知を発火した際に、重複通知を防ぐための通知済みキーをサーバー側に記録する（現行 `checkDueAssignments` 内の通知済み管理に対応）。  
  ※ **通知日時（`notifiedAt`）の改ざん・クライアント時計のずれを防ぐため、クライアント側から `notifiedAt` を送信・指定できない仕様とし、通知が記録された日時はサーバー側の現在時刻で自動記録する。**
- **認証**: 必要（Cookieセッション認証）
- **エンドポイント（URL）**: `/api/notifications/sent`
- **HTTPメソッド**: `POST`
- **リクエストヘッダー**:
  - `Content-Type: application/json`
  - `Cookie: session=<session_id>`（ブラウザが自動送信）
  - `X-CSRF-Token: <csrf_token>`（CSRF対策適用時・設計案）
- **リクエストパラメータ・JSON形式**:
  - リクエストボディ（JSON）: ※ `notifiedAt` はクライアントから送信しない（仮に送信された場合もサーバー側で採用しない／拒否する）。

| フィールド名 | 型 | 必須 | 説明・制約 |
|---|---|---|---|
| `scheduleKey` | string | 必須 | 通知済み判定キー（`<assignment_id>:<deadline>:<daysBefore>:<notifyTime>` 形式。対象課題がログインユーザー所有であること） |

- **レスポンスのJSON形式**:
  - 成功時（新規記録: `201 Created` / 同一キー記録済み: `200 OK`）:

| フィールド名 | 型 | 説明 |
|---|---|---|
| `scheduleKey` | string | 記録された通知済み判定キー |
| `notifiedAt` | integer | **サーバー側で記録した**通知日時（UNIXタイムスタンプms） |

- **HTTPステータスコード**: `200 OK`（既に記録済みの場合）, `201 Created`（新規記録時）, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `500 Internal Server Error`
- **エラー時の処理**:
  - `scheduleKey` 欠落・形式不正、またはクライアントから不正に `notifiedAt` を強制指定しようとした場合（厳格検証を採用する場合）は `400 Bad Request`。
  - `scheduleKey` に含まれる課題IDが存在しない場合は `404 Not Found`、他ユーザーの課題IDの場合は `403 Forbidden`。
  - 同一ユーザー・同一 `scheduleKey` が既に記録済みの場合は、既存の `notifiedAt` を上書きせずそのまま返却する（`200 OK`）。

- **具体的なリクエスト・レスポンス例**:
  - リクエスト:
    ```json
    {
      "scheduleKey": "1733700000000:2026-12-20:1:09:00"
    }
    ```
  - レスポンス例1：新規記録時（`201 Created`）
    ```json
    {
      "scheduleKey": "1733700000000:2026-12-20:1:09:00",
      "notifiedAt": 1734566400000
    }
    ```
  - レスポンス例2：同一キーが既に記録済みの場合（`200 OK`）
    ```json
    {
      "scheduleKey": "1733700000000:2026-12-20:1:09:00",
      "notifiedAt": 1734566400000
    }
    ```
  - エラーレスポンス例（`400 Bad Request`）:
    ```json
    {
      "error": {
        "code": "VALIDATION_ERROR",
        "message": "scheduleKeyの形式が不正です。",
        "details": {
          "scheduleKey": "<id>:<YYYY-MM-DD>:<daysBefore>:<HH:MM> 形式で指定してください。"
        }
      }
    }
    ```

---

## 6. 今後のFlask・DB実装に向けた確認事項（未確認項目の整理）

本フォルダにはバックエンド実装が存在しなかったため、実際にFlaskとデータベースで上記APIを実装・連携する際には、以下の未確認項目を決定・整合させる必要がある。

1. **データベースの実テーブル・カラム定義およびID型の確定（未確認）**
   - 実際に使用するRDBMS（SQLite / PostgreSQL / MySQL等）およびテーブル名・カラム名・文字列最大長の最終決定。特に現行JSでは `assignment.id` が `Date.now()`（数値）、`item.id` が `${Date.now()}-${Math.random()}`（文字列）で生成されているため、DB移行時は自動採番整数（`INTEGER PRIMARY KEY`）またはUUID文字列へ統一し、API-05〜09・API-14〜17の型定義を確定すること。
2. **Cookieセッション認証・CSRF対策・CORS設定の詳細確定（未確認）**
   - 本仕様書ではCookieセッション認証に統一したが、セッションデータの保持方式（Flask標準の署名付きCookieか、Flask-Session等によるサーバーサイドセッションか）、`SECRET_KEY` の管理方法、本番HTTPS環境での `SESSION_COOKIE_SECURE = True` 設定を確定する必要がある。
   - CSRF対策について、フロントエンドへCSRFトークンを配布する具体的な仕組み（例：HTMLテンプレート埋め込み、または専用の `GET /api/auth/csrf-token` 等の設計追加、あるいはAPI-04レスポンスへの同梱）と、フロントエンド・バックエンドが別オリジンで動作する場合のFlask-CORS設定（`supports_credentials=True`）および `fetch` の `credentials: "include"` 設定を確定すること。
3. **現行クライアント暗号化からサーバー保存・パスワードハッシュ化への移行方針（設計上の留意点）**
   - 現行はクライアント側で `PBKDF2` + `AES-GCM` 暗号化して `localStorage` に保存している。Web API化してサーバー側DBに課題・講義・持ち物を保存する場合、パスワードはサーバー側で `werkzeug.security.generate_password_hash` 等によりハッシュ化して保管し、HTTPS通信を行う設計へ切り替える必要がある。
4. **通知日時の返却形式の最終確定（未確認）**
   - API-18およびAPI-20の `notifiedAt` / `notifiedKeys` の値は現行JSの `now.getTime()` と整合させるため UNIXタイムスタンプ（ms、整数）としているが、実装時にISO 8601文字列（例: `"2026-12-19T09:00:00+09:00"`）へ統一する場合はAPI-18とAPI-20の両方を揃えて修正すること。
5. **未実装機能のフロントエンド・バックエンド追加実装（未確認・設計案）**
   - `GET /api/auth/me`（API-04）、`GET /api/assignments/<assignment_id>`（API-06）、`PATCH /api/assignments/<assignment_id>`（API-08：課題の編集・提出済みチェック・メモ）、および `lectureNotice`（講義開始前の実通知処理：`index.html` L174に「現在は画面上で設定を切り替える機能です」と記載）は、現時点ではフロントエンド側の実機能も含めて未実装であるため、UI追加と合わせて実装する必要がある。
