(() => {
  "use strict";

  const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

  class ApiError extends Error {
    constructor(message, status = 0, code = "API_ERROR", details = null) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.code = code;
      this.details = details;
    }
  }

  let csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  function setCsrfToken(token) {
    if (typeof token === "string" && token) {
      csrfToken = token;
      const meta = document.querySelector('meta[name="csrf-token"]');
      if (meta) {
        meta.setAttribute("content", token);
      }
    }
  }

  async function refreshCsrfToken() {
    const data = await request("/api/auth/csrf-token", { method: "GET" });
    if (data && data.csrfToken) {
      setCsrfToken(data.csrfToken);
    }
    return csrfToken;
  }

  async function request(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = { ...(options.headers || {}) };

    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }

    if (MUTATING_METHODS.has(method)) {
      if (!csrfToken) {
        await refreshCsrfToken();
      }
      if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
      }
    }

    let response;
    try {
      response = await fetch(path, {
        method,
        credentials: "same-origin",
        headers,
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined
      });
    } catch {
      throw new ApiError(
        "サーバーに接続できませんでした。ネットワークまたはサーバーの起動状態を確認してください。",
        0,
        "NETWORK_ERROR"
      );
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (data && typeof data.csrfToken === "string") {
      setCsrfToken(data.csrfToken);
    }

    if (!response.ok) {
      const errorObj = data && data.error ? data.error : {};
      const message = errorObj.message || `APIリクエストに失敗しました（HTTP ${response.status}）。`;
      const code = errorObj.code || "API_ERROR";
      const details = errorObj.details || null;

      if (response.status === 401 && typeof window.onTimetableUnauthorized === "function") {
        window.onTimetableUnauthorized(path);
      }

      throw new ApiError(message, response.status, code, details);
    }

    return data;
  }

  function buildQuery(params) {
    const search = new URLSearchParams();
    Object.entries(params || {}).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") {
        search.set(key, String(value));
      }
    });
    const qs = search.toString();
    return qs ? `?${qs}` : "";
  }

  window.TimetableAPI = {
    ApiError,
    refreshCsrfToken,

    register(email, password, passwordConfirm) {
      return request("/api/auth/register", {
        method: "POST",
        body: { email, password, passwordConfirm }
      });
    },

    login(email, password, remember = false) {
      return request("/api/auth/login", {
        method: "POST",
        body: { email, password, remember: Boolean(remember) }
      });
    },

    async logout() {
      const res = await request("/api/auth/logout", { method: "POST" });
      csrfToken = "";
      return res;
    },

    me() {
      return request("/api/auth/me", { method: "GET" });
    },

    updateSemester(semester) {
      return request("/api/auth/semester", {
        method: "PUT",
        body: { semester }
      });
    },

    getLectures(semester) {
      return request(`/api/lectures${buildQuery({ semester })}`, { method: "GET" });
    },

    saveLecture(semester, day, period, name) {
      return request("/api/lectures", {
        method: "PUT",
        body: { semester, day, period, name }
      });
    },

    deleteLecture(semester, day, period) {
      return request(`/api/lectures${buildQuery({ semester, day, period })}`, {
        method: "DELETE"
      });
    },

    importLectures(lecturesBySemester) {
      return request("/api/lectures/import", {
        method: "POST",
        body: { lecturesBySemester }
      });
    },

    getAssignments(semester, filters = {}) {
      return request(
        `/api/assignments${buildQuery({ semester, ...filters })}`,
        { method: "GET" }
      );
    },

    createAssignment(payload) {
      return request("/api/assignments", {
        method: "POST",
        body: payload
      });
    },

    updateAssignment(assignmentId, payload) {
      return request(`/api/assignments/${encodeURIComponent(assignmentId)}`, {
        method: "PATCH",
        body: payload
      });
    },

    deleteAssignment(assignmentId) {
      return request(`/api/assignments/${encodeURIComponent(assignmentId)}`, {
        method: "DELETE"
      });
    },

    getItems(semester, filters = {}) {
      return request(
        `/api/items${buildQuery({ semester, ...filters })}`,
        { method: "GET" }
      );
    },

    createItem(payload) {
      return request("/api/items", {
        method: "POST",
        body: payload
      });
    },

    updateItem(itemId, payload) {
      return request(`/api/items/${encodeURIComponent(itemId)}`, {
        method: "PATCH",
        body: payload
      });
    },

    deleteItem(itemId) {
      return request(`/api/items/${encodeURIComponent(itemId)}`, {
        method: "DELETE"
      });
    },

    getNotificationSettings() {
      return request("/api/notifications/settings", { method: "GET" });
    },

    updateNotificationSettings(payload) {
      return request("/api/notifications/settings", {
        method: "PUT",
        body: payload
      });
    },

    recordNotificationSent(scheduleKey) {
      return request("/api/notifications/sent", {
        method: "POST",
        body: { scheduleKey }
      });
    }
  };
})();
