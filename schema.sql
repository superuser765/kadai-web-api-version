PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  current_semester TEXT NOT NULL DEFAULT '後期' CHECK (current_semester IN ('前期', '後期')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lectures (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  semester TEXT NOT NULL CHECK (semester IN ('前期', '後期')),
  day TEXT NOT NULL CHECK (day IN ('月', '火', '水', '木', '金', '土')),
  period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 10),
  name TEXT NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  UNIQUE (user_id, semester, day, period)
);

CREATE TABLE IF NOT EXISTS assignments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  semester TEXT NOT NULL CHECK (semester IN ('前期', '後期')),
  day TEXT NOT NULL CHECK (day IN ('月', '火', '水', '木', '金', '土')),
  period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 10),
  title TEXT NOT NULL,
  deadline TEXT NOT NULL,
  is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
  memo TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  semester TEXT NOT NULL CHECK (semester IN ('前期', '後期')),
  day TEXT NOT NULL CHECK (day IN ('月', '火', '水', '木', '金', '土')),
  period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 10),
  title TEXT NOT NULL,
  checked INTEGER NOT NULL DEFAULT 0 CHECK (checked IN (0, 1)),
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notification_settings (
  user_id INTEGER PRIMARY KEY,
  deadline_notice INTEGER NOT NULL DEFAULT 1 CHECK (deadline_notice IN (0, 1)),
  lecture_notice INTEGER NOT NULL DEFAULT 0 CHECK (lecture_notice IN (0, 1)),
  days_before INTEGER NOT NULL DEFAULT 1 CHECK (days_before BETWEEN 0 AND 30),
  notify_time TEXT NOT NULL DEFAULT '09:00',
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notification_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  assignment_id INTEGER NOT NULL,
  schedule_key TEXT NOT NULL,
  notified_at INTEGER NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  FOREIGN KEY (assignment_id) REFERENCES assignments (id) ON DELETE CASCADE,
  UNIQUE (user_id, schedule_key)
);

CREATE INDEX IF NOT EXISTS idx_lectures_user_semester
  ON lectures (user_id, semester);

CREATE INDEX IF NOT EXISTS idx_assignments_user_semester_deadline
  ON assignments (user_id, semester, deadline);

CREATE INDEX IF NOT EXISTS idx_items_user_semester
  ON items (user_id, semester);

CREATE INDEX IF NOT EXISTS idx_notification_logs_user_assignment
  ON notification_logs (user_id, assignment_id);
