(() => {
  "use strict";

  const CHECK_INTERVAL_MS = 30000;
  const DEFAULT_SETTINGS = {
    deadlineNotice: true,
    lectureNotice: false,
    daysBefore: 1,
    notifyTime: "09:00",
    notifiedKeys: {}
  };

  let noticeSettings = structuredClone(DEFAULT_SETTINGS);
  let checkTimerId = null;
  let lastLoadedUserId = null;
  const pendingSendKeys = new Set();

  const appContent = document.getElementById("app-content");
  const deadlineCheckbox = document.getElementById("deadline-notice");
  const lectureCheckbox = document.getElementById("lecture-notice");
  const notificationPanel = document.querySelector("#notification-page .panel");
  const allAssignmentList = document.getElementById("all-assignment-list");

  if (!appContent || !deadlineCheckbox || !lectureCheckbox || !notificationPanel) {
    return;
  }

  /* 通知時間設定UIの構築 */
  const timePanel = document.createElement("section");
  timePanel.id = "deadline-time-panel";
  timePanel.className = "notice-time-panel";
  timePanel.innerHTML = `
    <h3>提出物の通知時間設定</h3>
    <p>提出期限の何日前の何時に通知するかを設定できます。</p>
    <div class="notice-time-controls">
      <div class="notice-time-field">
        <label for="deadline-days-before">通知する日</label>
        <select id="deadline-days-before">
          <option value="0">当日（提出期限日）</option>
          <option value="1">1日前</option>
          <option value="2">2日前</option>
          <option value="3">3日前</option>
          <option value="5">5日前</option>
          <option value="7">1週間前（7日前）</option>
        </select>
      </div>
      <div class="notice-time-field">
        <label for="deadline-notify-time">通知時刻</label>
        <input type="time" id="deadline-notify-time" value="09:00">
      </div>
    </div>
    <div class="notice-time-actions">
      <button type="button" id="request-browser-notice">ブラウザ通知を許可</button>
      <button type="button" id="test-deadline-notice" class="notice-secondary-button">テスト通知を送信</button>
      <span id="browser-notice-status" class="note"></span>
    </div>
    <p id="notice-time-status" class="note" role="status"></p>
    <div class="notice-schedule-box">
      <h4>通知予定の提出物</h4>
      <ul id="notice-schedule-list" class="setting-list"></ul>
    </div>
  `;

  const deadlineOption = deadlineCheckbox.closest(".notification-option");
  if (deadlineOption && deadlineOption.parentNode === notificationPanel) {
    deadlineOption.insertAdjacentElement("afterend", timePanel);
  } else {
    notificationPanel.appendChild(timePanel);
  }

  const toastContainer = document.createElement("div");
  toastContainer.id = "notice-toast-container";
  toastContainer.className = "notice-toast-container";
  toastContainer.setAttribute("aria-live", "polite");
  document.body.appendChild(toastContainer);

  const daysSelect = document.getElementById("deadline-days-before");
  const timeInput = document.getElementById("deadline-notify-time");
  const requestNoticeBtn = document.getElementById("request-browser-notice");
  const testNoticeBtn = document.getElementById("test-deadline-notice");
  const browserStatusEl = document.getElementById("browser-notice-status");
  const saveStatusEl = document.getElementById("notice-time-status");
  const scheduleListEl = document.getElementById("notice-schedule-list");

  function getActiveUser() {
    if (window.TimetableApp && typeof window.TimetableApp.getCurrentUser === "function") {
      return window.TimetableApp.getCurrentUser();
    }
    return null;
  }

  function getAssignmentsList() {
    if (window.TimetableApp && typeof window.TimetableApp.getAssignments === "function") {
      const list = window.TimetableApp.getAssignments();
      return Array.isArray(list) ? list : [];
    }
    return [];
  }

  function sanitizeSettings(raw) {
    const days = Number(raw && raw.daysBefore);
    const validDays = Number.isInteger(days) && days >= 0 && days <= 30 ? days : 1;
    const rawTime = raw && typeof raw.notifyTime === "string" ? raw.notifyTime : "09:00";
    const validTime = /^\d{2}:\d{2}$/.test(rawTime) ? rawTime : "09:00";
    const notifiedKeys =
      raw && raw.notifiedKeys && typeof raw.notifiedKeys === "object"
        ? raw.notifiedKeys
        : {};

    return {
      deadlineNotice: raw?.deadlineNotice !== false,
      lectureNotice: raw?.lectureNotice === true,
      daysBefore: validDays,
      notifyTime: validTime,
      notifiedKeys
    };
  }

  async function saveNoticeSettings(nextValues, statusMessage) {
    const prevSnapshot = structuredClone(noticeSettings);

    try {
      const saved = await TimetableAPI.updateNotificationSettings({
        deadlineNotice: nextValues.deadlineNotice,
        lectureNotice: nextValues.lectureNotice,
        daysBefore: nextValues.daysBefore,
        notifyTime: nextValues.notifyTime
      });
      noticeSettings = sanitizeSettings(saved);
      applySettingsToUI();
      renderScheduleList();
      if (statusMessage) {
        saveStatusEl.textContent = statusMessage;
      }
      saveStatusEl.classList.remove("status-error");
      return true;
    } catch (error) {
      noticeSettings = prevSnapshot;
      applySettingsToUI();
      renderScheduleList();
      saveStatusEl.textContent = `通知設定の保存に失敗しました：${error.message}`;
      saveStatusEl.classList.add("status-error");
      return false;
    }
  }

  async function loadNoticeSettingsForCurrentUser() {
    const user = getActiveUser();
    if (!user) return;

    lastLoadedUserId = user.id;
    try {
      const data = await TimetableAPI.getNotificationSettings();
      noticeSettings = sanitizeSettings(data);
      saveStatusEl.classList.remove("status-error");
      applySettingsToUI();
      renderScheduleList();
      await checkDueAssignments();
    } catch (error) {
      noticeSettings = structuredClone(DEFAULT_SETTINGS);
      applySettingsToUI();
      renderScheduleList();
      saveStatusEl.textContent = `通知設定の取得に失敗しました：${error.message}`;
      saveStatusEl.classList.add("status-error");
    }
  }

  function formatDaysLabel(daysBefore) {
    if (daysBefore === 0) return "当日";
    if (daysBefore === 7) return "1週間前（7日前）";
    return `${daysBefore}日前`;
  }

  function computeNotifyDate(deadlineStr, daysBefore, notifyTime) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(deadlineStr)) return null;
    if (!/^\d{2}:\d{2}$/.test(notifyTime)) return null;

    const [year, month, day] = deadlineStr.split("-").map(Number);
    const [hour, minute] = notifyTime.split(":").map(Number);

    return new Date(year, month - 1, day - daysBefore, hour, minute, 0, 0);
  }

  function formatDateTime(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    const hh = String(date.getHours()).padStart(2, "0");
    const mm = String(date.getMinutes()).padStart(2, "0");
    return `${y}-${m}-${d} ${hh}:${mm}`;
  }

  function getScheduleKey(item) {
    return `${item.id}:${item.deadline}:${noticeSettings.daysBefore}:${noticeSettings.notifyTime}`;
  }

  function updateBrowserNoticeStatus() {
    if (!("Notification" in window)) {
      browserStatusEl.textContent = "この環境ではブラウザ通知に非対応のため、アプリ内バナーで通知します。";
      requestNoticeBtn.disabled = true;
      return;
    }

    if (Notification.permission === "granted") {
      browserStatusEl.textContent = "ブラウザ通知：許可済み";
      requestNoticeBtn.disabled = true;
    } else if (Notification.permission === "denied") {
      browserStatusEl.textContent = "ブラウザ通知がブロックされています（アプリ内バナーで通知します）。";
      requestNoticeBtn.disabled = true;
    } else {
      browserStatusEl.textContent = "未許可（許可するとデスクトップにも通知されます）";
      requestNoticeBtn.disabled = false;
    }
  }

  function applySettingsToUI() {
    deadlineCheckbox.checked = noticeSettings.deadlineNotice;
    lectureCheckbox.checked = noticeSettings.lectureNotice;
    daysSelect.value = String(noticeSettings.daysBefore);
    timeInput.value = noticeSettings.notifyTime;

    const enabled = deadlineCheckbox.checked;
    daysSelect.disabled = !enabled;
    timeInput.disabled = !enabled;
    testNoticeBtn.disabled = !enabled;

    saveStatusEl.textContent = enabled
      ? `現在の設定：提出期限の${formatDaysLabel(noticeSettings.daysBefore)} ${noticeSettings.notifyTime} に通知`
      : "「提出期限の通知」がオフのため、通知は停止中です。";

    updateBrowserNoticeStatus();
  }

  function showToast(title, body) {
    const toast = document.createElement("div");
    toast.className = "notice-toast";

    const header = document.createElement("div");
    header.className = "notice-toast-header";

    const strong = document.createElement("strong");
    strong.textContent = title;

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "notice-toast-close";
    closeBtn.textContent = "×";
    closeBtn.setAttribute("aria-label", "通知を閉じる");
    closeBtn.addEventListener("click", () => {
      toast.remove();
    });

    header.appendChild(strong);
    header.appendChild(closeBtn);

    const messageEl = document.createElement("p");
    messageEl.className = "notice-toast-body";
    messageEl.textContent = body;

    toast.appendChild(header);
    toast.appendChild(messageEl);
    toastContainer.appendChild(toast);

    setTimeout(() => {
      if (toast.parentNode) {
        toast.remove();
      }
    }, 10000);
  }

  function dispatchNotification(title, body) {
    showToast(title, body);

    if ("Notification" in window && Notification.permission === "granted") {
      try {
        new Notification(title, { body });
      } catch (error) {
        console.error(error);
      }
    }
  }

  function renderScheduleList() {
    scheduleListEl.replaceChildren();
    const listItems = getAssignmentsList();

    if (listItems.length === 0) {
      const li = document.createElement("li");
      li.textContent = "登録されている提出物はありません。";
      scheduleListEl.appendChild(li);
      return;
    }

    if (!deadlineCheckbox.checked) {
      const li = document.createElement("li");
      li.textContent = "提出期限の通知がオフになっています。";
      scheduleListEl.appendChild(li);
      return;
    }

    const now = new Date();
    const sorted = [...listItems].sort((a, b) => String(a.deadline || "").localeCompare(String(b.deadline || "")));

    sorted.forEach(item => {
      const li = document.createElement("li");
      const notifyAt = computeNotifyDate(
        item.deadline,
        noticeSettings.daysBefore,
        noticeSettings.notifyTime
      );
      const deadlineEnd = computeNotifyDate(item.deadline, 0, "23:59");

      if (!notifyAt || !deadlineEnd) {
        li.textContent = `${item.title}（期限：${item.deadline}）`;
        scheduleListEl.appendChild(li);
        return;
      }

      const scheduleKey = getScheduleKey(item);
      const isSent = Boolean(noticeSettings.notifiedKeys[scheduleKey]);
      const baseText = `${item.title}（期限：${item.deadline}）→ 通知予定：${formatDateTime(notifyAt)}`;

      if (isSent) {
        li.textContent = `${baseText} `;
        const badge = document.createElement("span");
        badge.className = "notice-schedule-sent";
        badge.textContent = "[通知済み]";
        li.appendChild(badge);
      } else if (now > deadlineEnd) {
        li.className = "notice-schedule-past";
        li.textContent = `${baseText} [期限経過]`;
      } else {
        li.textContent = baseText;
      }

      scheduleListEl.appendChild(li);
    });
  }

  async function checkDueAssignments() {
    const user = getActiveUser();
    if (appContent.hidden || !user || !deadlineCheckbox.checked) {
      return;
    }

    const now = new Date();
    const listItems = getAssignmentsList();
    let anyRecorded = false;

    for (const item of listItems) {
      const notifyAt = computeNotifyDate(
        item.deadline,
        noticeSettings.daysBefore,
        noticeSettings.notifyTime
      );
      const deadlineEnd = computeNotifyDate(item.deadline, 0, "23:59");

      if (!notifyAt || !deadlineEnd) continue;

      if (now >= notifyAt && now <= deadlineEnd) {
        const key = getScheduleKey(item);
        if (noticeSettings.notifiedKeys[key] || pendingSendKeys.has(key)) {
          continue;
        }

        pendingSendKeys.add(key);
        try {
          const res = await TimetableAPI.recordNotificationSent(key);
          noticeSettings.notifiedKeys[key] = res.notifiedAt;
          anyRecorded = true;

          dispatchNotification(
            "提出物の期限通知",
            `${item.title}（${item.day}曜日${item.period}限／提出期限：${item.deadline}）`
          );
        } catch (error) {
          console.error(error);
        } finally {
          pendingSendKeys.delete(key);
        }
      }
    }

    if (anyRecorded) {
      renderScheduleList();
    }
  }

  function startCheckTimer() {
    if (checkTimerId !== null) return;
    checkTimerId = setInterval(checkDueAssignments, CHECK_INTERVAL_MS);
  }

  function stopCheckTimer() {
    if (checkTimerId !== null) {
      clearInterval(checkTimerId);
      checkTimerId = null;
    }
  }

  async function handleSettingsChange(customMessage) {
    const nextValues = {
      deadlineNotice: deadlineCheckbox.checked,
      lectureNotice: lectureCheckbox.checked,
      daysBefore: Number(daysSelect.value),
      notifyTime: timeInput.value || "09:00"
    };

    const ok = await saveNoticeSettings(nextValues, customMessage);
    if (ok && nextValues.deadlineNotice) {
      await checkDueAssignments();
    }
  }

  daysSelect.addEventListener("change", () => {
    const days = Number(daysSelect.value);
    const time = timeInput.value || "09:00";
    handleSettingsChange(
      `設定を保存しました：提出期限の${formatDaysLabel(days)} ${time} に通知`
    );
  });

  timeInput.addEventListener("change", () => {
    const days = Number(daysSelect.value);
    const time = timeInput.value || "09:00";
    handleSettingsChange(
      `設定を保存しました：提出期限の${formatDaysLabel(days)} ${time} に通知`
    );
  });

  deadlineCheckbox.addEventListener("change", () => {
    handleSettingsChange();
  });

  lectureCheckbox.addEventListener("change", () => {
    handleSettingsChange();
  });

  requestNoticeBtn.addEventListener("click", async () => {
    if (!("Notification" in window)) {
      updateBrowserNoticeStatus();
      return;
    }

    try {
      await Notification.requestPermission();
    } catch (error) {
      console.error(error);
    }

    updateBrowserNoticeStatus();
  });

  testNoticeBtn.addEventListener("click", () => {
    const label = formatDaysLabel(noticeSettings.daysBefore);
    dispatchNotification(
      "提出物通知（テスト）",
      `提出期限の${label} ${noticeSettings.notifyTime} にこのような通知が届きます。`
    );
  });

  /* 通知タブ選択時に予定一覧を更新 */
  document.querySelectorAll(".nav-button").forEach(button => {
    button.addEventListener("click", () => {
      if (button.dataset.page === "notification-page") {
        updateBrowserNoticeStatus();
        renderScheduleList();
      }
    });
  });

  /* ログイン・ログアウト状態を監視 */
  function syncAuthVisibility() {
    const user = getActiveUser();
    const isLoggedIn = !appContent.hidden && Boolean(user);

    if (isLoggedIn) {
      startCheckTimer();
      if (lastLoadedUserId !== user.id) {
        loadNoticeSettingsForCurrentUser();
      }
    } else {
      stopCheckTimer();
      lastLoadedUserId = null;
      pendingSendKeys.clear();
      noticeSettings = structuredClone(DEFAULT_SETTINGS);
      toastContainer.replaceChildren();
      applySettingsToUI();
      renderScheduleList();
    }
  }

  const authObserver = new MutationObserver(syncAuthVisibility);
  authObserver.observe(appContent, { attributes: true, attributeFilter: ["hidden"] });

  document.addEventListener("timetable:assignments-updated", () => {
    if (!appContent.hidden) {
      renderScheduleList();
      checkDueAssignments();
    }
  });

  if (allAssignmentList) {
    const assignmentObserver = new MutationObserver(() => {
      if (!appContent.hidden) {
        renderScheduleList();
      }
    });
    assignmentObserver.observe(allAssignmentList, { childList: true });
  }

  applySettingsToUI();
  renderScheduleList();
  syncAuthVisibility();
})();
