"use strict";

const days = ["月", "火", "水", "木", "金", "土"];
const DOMAIN_REGEX = /^[^@\s]+@chibatech\.ac\.jp$/i;

let semester = "後期";
let lectures = [];
let assignments = [];
let items = [];
let selectedDay = null;
let selectedPeriod = null;
let currentUser = null;

const timetable = document.getElementById("timetable");
const excelInput = document.getElementById("excel-file");
const importMessage = document.getElementById("import-message");
const importPreview = document.getElementById("import-preview");
let pendingImport = null;
let importGeneration = 0;

window.TimetableApp = {
  getCurrentUser() {
    return currentUser;
  },
  getAssignments() {
    return assignments;
  }
};

function setStatusMessage(elementId, text, type = "") {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.textContent = text || "";
  el.classList.remove("status-error", "status-success");
  if (type === "error") el.classList.add("status-error");
  if (type === "success") el.classList.add("status-success");
}

function clearAppMessages() {
  setStatusMessage("timetable-message", "");
  setStatusMessage("lecture-message", "");
  setStatusMessage("assignment-list-message", "");
  setStatusMessage("item-list-message", "");
}

function resetLocalSessionState() {
  currentUser = null;
  selectedDay = null;
  selectedPeriod = null;
  semester = "後期";
  lectures = [];
  assignments = [];
  items = [];
  pendingImport = null;
  importGeneration++;
  importPreview.hidden = true;
  excelInput.value = "";
  importMessage.textContent = "";
  clearAppMessages();
}

window.onTimetableUnauthorized = path => {
  if (path === "/api/auth/me" || path === "/api/auth/login" || path === "/api/auth/logout") {
    return;
  }
  resetLocalSessionState();
  showAuth();
  setStatusMessage("auth-message", "セッションが切れました。再度ログインしてください。", "error");
};

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#39;"
  }[ch]));
}

function notifyAssignmentsUpdated() {
  document.dispatchEvent(new CustomEvent("timetable:assignments-updated"));
}

async function loadSemesterData(targetSemester) {
  const [lecturesRes, assignmentsRes, itemsRes] = await Promise.all([
    TimetableAPI.getLectures(targetSemester),
    TimetableAPI.getAssignments(targetSemester),
    TimetableAPI.getItems(targetSemester)
  ]);

  semester = lecturesRes.semester || targetSemester;
  lectures = Array.isArray(lecturesRes.lectures) ? lecturesRes.lectures : [];
  assignments = Array.isArray(assignmentsRes.assignments) ? assignmentsRes.assignments : [];
  items = Array.isArray(itemsRes.items) ? itemsRes.items : [];
  document.getElementById("semester-select").value = semester;

  showTimetable();
  showAllAssignments();
  showAllItems();
  if (selectedDay !== null && selectedPeriod !== null) {
    showLectureAssignments();
    showLectureItems();
  }
  notifyAssignmentsUpdated();
}

/* 認証画面表示 */
function showAuth() {
  document.getElementById("auth-page").hidden = false;
  document.getElementById("app-content").hidden = true;
  setStatusMessage("auth-message", "");
}

/* アプリ表示 */
function showApp() {
  document.getElementById("auth-page").hidden = true;
  document.getElementById("app-content").hidden = false;
  showPage("timetable-page");
}

/* 画面切り替え */
function showPage(pageId) {
  document.querySelectorAll(".page").forEach(page => {
    page.classList.remove("active");
  });

  document.getElementById(pageId).classList.add("active");

  document.querySelectorAll(".nav-button").forEach(button => {
    button.classList.toggle("active", button.dataset.page === pageId);
  });

  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* 下部タブ */
document.querySelectorAll(".nav-button").forEach(button => {
  button.addEventListener("click", () => {
    showPage(button.dataset.page);
    clearAppMessages();

    if (button.dataset.page === "assignment-page") {
      showAllAssignments();
    }
    if (button.dataset.page === "item-page") {
      showAllItems();
    }
  });
});

/* 時間割表示 */
function showTimetable() {
  let html = "<table><tr><th>時限</th>";

  days.forEach(day => {
    html += `<th>${day}</th>`;
  });

  html += "</tr>";

  for (let period = 1; period <= 10; period++) {
    html += `<tr><th>${period}限</th>`;

    days.forEach(day => {
      const lecture = lectures.find(
        item => item.day === day && item.period === period
      );

      html += `
        <td>
          <div class="lecture">
            <span>${lecture ? escapeHTML(lecture.name) : ""}</span>
            <button type="button"
              class="lecture-plus"
              data-day="${day}"
              data-period="${period}">＋</button>
          </div>
        </td>`;
    });

    html += "</tr>";
  }

  html += "</table>";
  timetable.innerHTML = html;
}

/* ＋ボタン */
timetable.addEventListener("click", event => {
  const button = event.target.closest(".lecture-plus");
  if (!button) return;

  selectedDay = button.dataset.day;
  selectedPeriod = Number(button.dataset.period);
  setStatusMessage("lecture-message", "");

  const lecture = lectures.find(
    item => item.day === selectedDay && item.period === selectedPeriod
  );

  document.getElementById("lecture-name").textContent =
    `${selectedDay}曜日 ${selectedPeriod}限`;

  document.getElementById("lecture-edit").hidden = false;
  document.getElementById("lecture-title").value = lecture ? lecture.name : "";

  showLectureAssignments();
  showLectureItems();
  showPage("detail-page");
});

/* 時間割へ戻る */
document.getElementById("back-button").addEventListener("click", () => {
  setStatusMessage("lecture-message", "");
  showPage("timetable-page");
});

/* 講義名登録・変更 */
document.getElementById("lecture-save").addEventListener("click", async () => {
  if (selectedDay === null || selectedPeriod === null) return;

  const name = document.getElementById("lecture-title").value.trim();
  if (!name) {
    setStatusMessage("lecture-message", "講義名を入力してください。", "error");
    alert("講義名を入力してください。");
    return;
  }

  try {
    const res = await TimetableAPI.saveLecture(semester, selectedDay, selectedPeriod, name);
    const saved = res.lecture;

    const existing = lectures.find(
      item => item.day === selectedDay && item.period === selectedPeriod
    );
    if (existing) {
      existing.name = saved.name;
    } else {
      lectures.push({
        day: saved.day,
        period: saved.period,
        name: saved.name
      });
    }

    assignments.forEach(item => {
      if (item.day === saved.day && item.period === saved.period) {
        item.lectureName = saved.name;
      }
    });
    items.forEach(item => {
      if (item.day === saved.day && item.period === saved.period) {
        item.lectureName = saved.name;
      }
    });

    document.getElementById("lecture-name").textContent =
      `${selectedDay}曜日 ${selectedPeriod}限：${saved.name}`;
    setStatusMessage("lecture-message", res.message || "講義名を登録しました。", "success");

    showTimetable();
    showAllAssignments();
    showAllItems();
    alert(res.message || "講義名を登録しました。");
  } catch (error) {
    setStatusMessage("lecture-message", error.message, "error");
  }
});

/* 講義削除 */
document.getElementById("lecture-delete").addEventListener("click", async () => {
  if (selectedDay === null || selectedPeriod === null) return;

  try {
    const res = await TimetableAPI.deleteLecture(semester, selectedDay, selectedPeriod);

    lectures = lectures.filter(
      item => !(item.day === selectedDay && item.period === selectedPeriod)
    );
    assignments = assignments.filter(
      item => !(item.day === selectedDay && item.period === selectedPeriod)
    );
    items = items.filter(
      item => !(item.day === selectedDay && item.period === selectedPeriod)
    );

    document.getElementById("lecture-title").value = "";
    document.getElementById("lecture-name").textContent = "講義を削除しました。";
    setStatusMessage("lecture-message", res.message || "講義を削除しました。", "success");

    showTimetable();
    showLectureAssignments();
    showLectureItems();
    showAllAssignments();
    showAllItems();
    notifyAssignmentsUpdated();
  } catch (error) {
    setStatusMessage("lecture-message", error.message, "error");
  }
});

/* 提出物追加 */
document.getElementById("assignment-form").addEventListener("submit", async event => {
  event.preventDefault();

  if (selectedDay === null || selectedPeriod === null) {
    alert("先に講義を選択してください。");
    return;
  }

  const lecture = lectures.find(
    item => item.day === selectedDay && item.period === selectedPeriod
  );
  if (!lecture) {
    setStatusMessage("lecture-message", "先にこの曜日・時限の授業を登録してください。", "error");
    alert("先にこの曜日・時限の授業を登録してください。");
    return;
  }

  const title = document.getElementById("assignment-title").value.trim();
  const deadline = document.getElementById("assignment-deadline").value;
  if (!title || !deadline) {
    setStatusMessage("lecture-message", "提出物の名前と提出期限を入力してください。", "error");
    return;
  }

  try {
    const res = await TimetableAPI.createAssignment({
      semester,
      day: selectedDay,
      period: selectedPeriod,
      title,
      deadline
    });
    assignments.push(res.assignment);
    event.target.reset();
    setStatusMessage("lecture-message", "提出物を追加しました。", "success");

    showLectureAssignments();
    showAllAssignments();
    notifyAssignmentsUpdated();
  } catch (error) {
    setStatusMessage("lecture-message", error.message, "error");
  }
});

/* 持ち物の追加 */
document.getElementById("item-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (selectedDay === null || selectedPeriod === null) return;

  const lecture = lectures.find(
    item => item.day === selectedDay && item.period === selectedPeriod
  );
  if (!lecture) {
    setStatusMessage("lecture-message", "先にこの曜日・時限の授業を登録してください。", "error");
    alert("先にこの曜日・時限の授業を登録してください。");
    return;
  }

  const input = document.getElementById("item-title");
  const title = input.value.trim();
  if (!title) {
    setStatusMessage("lecture-message", "持ち物名を入力してください。", "error");
    return;
  }

  try {
    const res = await TimetableAPI.createItem({
      semester,
      day: selectedDay,
      period: selectedPeriod,
      title
    });
    items.push(res.item);
    input.value = "";
    setStatusMessage("lecture-message", "持ち物を追加しました。", "success");
    showLectureItems();
    showAllItems();
  } catch (error) {
    setStatusMessage("lecture-message", error.message, "error");
  }
});

/* 選択講義の持ち物一覧 */
function showLectureItems() {
  const list = document.getElementById("lecture-item-list");
  if (!list) return;
  list.replaceChildren();

  const lectureItems = items.filter(
    item => item.day === selectedDay && item.period === selectedPeriod
  );
  if (lectureItems.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "持ち物は登録されていません。";
    list.appendChild(empty);
    return;
  }

  lectureItems.forEach(item => {
    const li = document.createElement("li");
    li.className = "item-row";

    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = item.checked === true;

    const name = document.createElement("span");
    name.textContent = item.title;
    if (item.checked) name.classList.add("item-checked");

    checkbox.addEventListener("change", async () => {
      const nextChecked = checkbox.checked;
      checkbox.disabled = true;
      try {
        const res = await TimetableAPI.updateItem(item.id, { checked: nextChecked });
        item.checked = res.item.checked;
        checkbox.checked = item.checked;
        name.classList.toggle("item-checked", item.checked);
        setStatusMessage("lecture-message", "");
        showAllItems();
      } catch (error) {
        checkbox.checked = !nextChecked;
        name.classList.toggle("item-checked", !nextChecked);
        setStatusMessage("lecture-message", error.message, "error");
      } finally {
        checkbox.disabled = false;
      }
    });

    label.append(checkbox, name);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "delete-button";
    button.textContent = "削除";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await TimetableAPI.deleteItem(item.id);
        items = items.filter(entry => entry.id !== item.id);
        setStatusMessage("lecture-message", "");
        showLectureItems();
        showAllItems();
      } catch (error) {
        button.disabled = false;
        setStatusMessage("lecture-message", error.message, "error");
      }
    });

    li.append(label, button);
    list.appendChild(li);
  });
}

/* 選択講義の提出物 */
function showLectureAssignments() {
  const list = document.getElementById("lecture-assignment-list");
  list.replaceChildren();

  const lectureAssignments = assignments
    .filter(item => item.day === selectedDay && item.period === selectedPeriod)
    .sort((a, b) => String(a.deadline || "").localeCompare(String(b.deadline || "")));

  lectureAssignments.forEach(item => {
    const li = document.createElement("li");
    li.textContent = `${item.title}（期限：${item.deadline}）`;

    const button = document.createElement("button");
    button.textContent = "削除";
    button.className = "delete-button";
    button.type = "button";

    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await TimetableAPI.deleteAssignment(item.id);
        assignments = assignments.filter(a => a.id !== item.id);
        setStatusMessage("lecture-message", "");
        showLectureAssignments();
        showAllAssignments();
        notifyAssignmentsUpdated();
      } catch (error) {
        button.disabled = false;
        setStatusMessage("lecture-message", error.message, "error");
      }
    });

    li.appendChild(button);
    list.appendChild(li);
  });
}

/* 曜日・時限から授業名を取得 */
function getLectureName(day, period, fallbackName) {
  const lecture = lectures.find(
    entry => entry.day === day && entry.period === period
  );
  return lecture?.name || fallbackName || "授業名未設定";
}

/* 全提出物一覧 */
function showAllAssignments() {
  const list = document.getElementById("all-assignment-list");
  list.replaceChildren();

  if (assignments.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "登録されている提出物はありません。";
    list.appendChild(empty);
    return;
  }

  const sortedAssignments = [...assignments].sort((a, b) => {
    const dateA = String(a.deadline || "");
    const dateB = String(b.deadline || "");
    return dateA.localeCompare(dateB);
  });

  sortedAssignments.forEach(item => {
    const li = document.createElement("li");

    const lectureName = getLectureName(item.day, item.period, item.lectureName);
    li.textContent =
      `${item.title} ／ 授業名：${lectureName} ／ 期限：${item.deadline}`;

    const button = document.createElement("button");
    button.textContent = "削除";
    button.type = "button";
    button.className = "delete-button";

    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await TimetableAPI.deleteAssignment(item.id);
        assignments = assignments.filter(a => a.id !== item.id);
        setStatusMessage("assignment-list-message", "");
        showAllAssignments();
        if (selectedDay !== null) {
          showLectureAssignments();
        }
        notifyAssignmentsUpdated();
      } catch (error) {
        button.disabled = false;
        setStatusMessage("assignment-list-message", error.message, "error");
      }
    });

    li.appendChild(button);
    list.appendChild(li);
  });
}

/* 全持ち物一覧 */
function showAllItems() {
  const list = document.getElementById("all-item-list");
  if (!list) return;
  list.replaceChildren();

  if (items.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "登録されている持ち物はありません。";
    list.appendChild(empty);
    return;
  }

  const sortedItems = [...items].sort((a, b) =>
    days.indexOf(a.day) - days.indexOf(b.day) || a.period - b.period
  );

  sortedItems.forEach(item => {
    const li = document.createElement("li");
    li.className = "item-row all-item-row";

    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = item.checked === true;

    const name = document.createElement("span");
    const lectureName = getLectureName(item.day, item.period, item.lectureName);
    name.textContent = `${item.title} ／ 授業名：${lectureName}`;
    if (item.checked) name.classList.add("item-checked");

    checkbox.addEventListener("change", async () => {
      const nextChecked = checkbox.checked;
      checkbox.disabled = true;
      try {
        const res = await TimetableAPI.updateItem(item.id, { checked: nextChecked });
        item.checked = res.item.checked;
        checkbox.checked = item.checked;
        name.classList.toggle("item-checked", item.checked);
        setStatusMessage("item-list-message", "");
        if (selectedDay !== null) showLectureItems();
      } catch (error) {
        checkbox.checked = !nextChecked;
        name.classList.toggle("item-checked", !nextChecked);
        setStatusMessage("item-list-message", error.message, "error");
      } finally {
        checkbox.disabled = false;
      }
    });

    label.append(checkbox, name);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "delete-button";
    button.textContent = "削除";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await TimetableAPI.deleteItem(item.id);
        items = items.filter(entry => entry.id !== item.id);
        setStatusMessage("item-list-message", "");
        showAllItems();
        if (selectedDay !== null) showLectureItems();
      } catch (error) {
        button.disabled = false;
        setStatusMessage("item-list-message", error.message, "error");
      }
    });

    li.append(label, button);
    list.appendChild(li);
  });
}

/* アカウント登録 */
document.getElementById("register-form").addEventListener("submit", async event => {
  event.preventDefault();

  const email = document.getElementById("register-email").value.trim().toLowerCase();
  const password = document.getElementById("register-password").value;
  const confirmPassword = document.getElementById("register-confirm").value;

  if (!DOMAIN_REGEX.test(email)) {
    setStatusMessage("auth-message", "大学メール（@chibatech.ac.jp）のみ登録できます。", "error");
    return;
  }

  if (password.length < 12) {
    setStatusMessage("auth-message", "パスワードは12文字以上にしてください。", "error");
    return;
  }

  if (password !== confirmPassword) {
    setStatusMessage("auth-message", "パスワードが一致しません。", "error");
    return;
  }

  try {
    const res = await TimetableAPI.register(email, password, confirmPassword);
    setStatusMessage("auth-message", res.message || "登録しました。ログインしてください。", "success");
    document.getElementById("register-form").reset();
  } catch (error) {
    setStatusMessage("auth-message", error.message, "error");
  }
});

/* ログイン */
document.getElementById("login-form").addEventListener("submit", async event => {
  event.preventDefault();

  const email = document.getElementById("login-email").value.trim().toLowerCase();
  const password = document.getElementById("login-password").value;
  const remember = document.getElementById("remember-login").checked;

  if (!DOMAIN_REGEX.test(email)) {
    setStatusMessage("auth-message", "大学メール（@chibatech.ac.jp）のみログインできます。", "error");
    return;
  }

  if (!password) {
    setStatusMessage("auth-message", "パスワードを入力してください。", "error");
    return;
  }

  try {
    const res = await TimetableAPI.login(email, password, remember);
    currentUser = res.user;
    await loadSemesterData(res.user.currentSemester || "後期");
    document.getElementById("login-form").reset();
    showApp();
  } catch (error) {
    currentUser = null;
    setStatusMessage("auth-message", error.message, "error");
  }
});

/* ログアウト */
document.getElementById("logout-button").addEventListener("click", async () => {
  try {
    await TimetableAPI.logout();
  } catch (error) {
    if (error.status !== 401) {
      setStatusMessage("timetable-message", error.message, "error");
      return;
    }
  }

  resetLocalSessionState();
  document.getElementById("login-form").reset();
  document.getElementById("register-form").reset();
  showAuth();
  TimetableAPI.refreshCsrfToken().catch(() => {});
});

// 学校のExcel時間割（各学期が複数シートに分かれる形式）を読み込む。
// 曜日は8行目の見出し、時限はC列、授業は各曜日の先頭列を使用する。
function excelCell(sheet, row, col) {
  const cell = sheet[XLSX.utils.encode_cell({ r: row, c: col })];
  return String(cell?.w ?? cell?.v ?? "").trim();
}

function cleanCourseTitle(value) {
  return String(value)
    .replace(/[\s　]*高度[\s　]*[０-９0-9]*年?.*$/u, "")
    .replace(/[\s　]*※.*$/u, "")
    .replace(/[\s　]*[［\[].*$/u, "")
    .replace(/[\s　]+$/u, "")
    .trim();
}

function lectureNameFromPeriod(sheet, startRow, endRow, col, period) {
  let titleRow = startRow;
  if ((period === 5 || period === 9) && startRow > 0 && excelCell(sheet, startRow - 1, col)) {
    titleRow = startRow - 1;
  }
  const first = excelCell(sheet, titleRow, col);
  if (!first) return "";
  let title = cleanCourseTitle(first);
  if (/高度|※|[［\[]/.test(first)) return title;
  if (/高$/.test(title) && /^度[０-９0-9]*年/.test(excelCell(sheet, titleRow + 1, col))) {
    return title.slice(0, -1).trim();
  }

  for (let r = titleRow + 1; r < Math.min(endRow, titleRow + 4); r++) {
    const next = excelCell(sheet, r, col);
    if (!next) break;
    if (/^(?:[［\[]|[0-9０-９]+単位|講義室|演習室)/u.test(next)) break;
    if (/講義室|演習室|キャンパス|単位|複数回|定員有/u.test(next)) break;
    if (/高度|※/u.test(next)) {
      title += cleanCourseTitle(next);
    }
    break;
  }
  return title.replace(/[\s　]+/gu, " ").trim();
}

function extractTimetable(workbook) {
  const found = { "前期": new Map(), "後期": new Map() };
  const sheetSettings = [
    { index: 0, term: "前期", min: 1, max: 5 },
    { index: 1, term: "前期", min: 6, max: 10 },
    { index: 3, term: "後期", min: 1, max: 5 },
    { index: 4, term: "後期", min: 6, max: 10 }
  ];
  const dayCols = [
    { day: "月", col: 3 },
    { day: "火", col: 9 },
    { day: "水", col: 15 },
    { day: "木", col: 21 },
    { day: "金", col: 27 },
    { day: "土", col: 33 }
  ];
  for (const { index, term, min, max } of sheetSettings) {
    const sheetName = workbook.SheetNames[index];
    const sheet = workbook.Sheets[sheetName];
    if (!sheet?.["!ref"]) continue;
    const heading = excelCell(sheet, 6, 2);
    if (!heading.includes(term)) continue;
    if (excelCell(sheet, 7, 3) !== "月曜日" || excelCell(sheet, 7, 9) !== "火曜日") continue;
    const range = XLSX.utils.decode_range(sheet["!ref"]);
    const periods = [];
    for (let r = 8; r <= range.e.r; r++) {
      const value = excelCell(sheet, r, 2);
      if (/^(?:10|[1-9])$/.test(value)) {
        const period = Number(value);
        if (period >= min && period <= max) periods.push({ row: r, period });
      }
    }
    for (let i = 0; i < periods.length; i++) {
      const { row, period } = periods[i];
      const endRow = periods[i + 1]?.row ?? range.e.r + 1;
      for (const { day, col } of dayCols) {
        const name = lectureNameFromPeriod(sheet, row, endRow, col, period);
        if (name && !/^[0-9０-９]+\s*単位$/u.test(name)) {
          found[term].set(`${day}-${period}`, { day, period, name });
        }
      }
    }
  }
  return Object.fromEntries(Object.entries(found).map(([term, map]) => [term, [...map.values()]]));
}

excelInput.addEventListener("change", async () => {
  const generation = ++importGeneration;
  if (!currentUser) return;
  pendingImport = null;
  importPreview.hidden = true;
  const file = excelInput.files?.[0];
  if (!file) return;
  if (typeof XLSX === "undefined") {
    importMessage.textContent = "Excel解析ライブラリを読み込めませんでした。インターネット接続を確認してください。";
    return;
  }
  try {
    const workbook = XLSX.read(await file.arrayBuffer(), { type: "array" });
    if (generation !== importGeneration || !currentUser) return;
    const result = extractTimetable(workbook);
    const total = result["前期"].length + result["後期"].length;
    if (!result["前期"].length || !result["後期"].length) {
      throw new Error("前期または後期の時間割を読み取れませんでした。Excelのシート構成を確認してください。");
    }
    if (!total) {
      throw new Error("曜日・時限を読み取れませんでした。学校の時間割形式を確認してください。");
    }
    pendingImport = result;
    document.getElementById("preview-summary").textContent =
      `前期：${result["前期"].length}件 ／ 後期：${result["後期"].length}件。既存の講義設定は置き換わりますが、提出物は保持します。`;
    importMessage.textContent = "読み込みに成功しました。反映前に件数を確認してください。";
    importPreview.hidden = false;
  } catch (error) {
    if (generation !== importGeneration) return;
    importMessage.textContent = `読み込み失敗：${error.message}`;
  }
});

document.getElementById("import-apply").addEventListener("click", async () => {
  if (!pendingImport || !currentUser) return;

  const applyButton = document.getElementById("import-apply");
  applyButton.disabled = true;
  try {
    const res = await TimetableAPI.importLectures(pendingImport);
    await loadSemesterData(semester);
    importMessage.textContent =
      res.message || "インポートを反映しました。前期・後期を切り替えて確認できます。";
    importPreview.hidden = true;
    excelInput.value = "";
    pendingImport = null;
  } catch (error) {
    importMessage.textContent = `反映失敗：${error.message}`;
  } finally {
    applyButton.disabled = false;
  }
});

document.getElementById("import-cancel").addEventListener("click", () => {
  importGeneration++;
  pendingImport = null;
  importPreview.hidden = true;
  excelInput.value = "";
  importMessage.textContent = "インポートをキャンセルしました。";
});

/* 学期切り替え */
document.getElementById("semester-select").addEventListener("change", async event => {
  const nextSemester = event.target.value;
  if (!currentUser || !["前期", "後期"].includes(nextSemester)) return;

  const prevSemester = semester;
  try {
    await TimetableAPI.updateSemester(nextSemester);
    currentUser.currentSemester = nextSemester;
    selectedDay = null;
    selectedPeriod = null;
    await loadSemesterData(nextSemester);
    setStatusMessage("timetable-message", "");
    showPage("timetable-page");
  } catch (error) {
    event.target.value = prevSemester;
    setStatusMessage("timetable-message", error.message, "error");
  }
});

/* セッション確認による自動ログイン */
async function initializeApp() {
  try {
    const res = await TimetableAPI.me();
    currentUser = res.user;
    await loadSemesterData(res.user.currentSemester || "後期");
    showApp();
  } catch (error) {
    currentUser = null;
    showAuth();
    if (error.status !== 401) {
      setStatusMessage("auth-message", error.message, "error");
    }
  }
}

initializeApp();
