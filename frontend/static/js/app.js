/* FinPulse Core Frontend Helpers: API fetch with CSRF, Currency Formatting, Theme & Toasts */
window.FinPulse = (() => {
  const getCsrfToken = () => {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  };

  const getCurrencySymbol = () => {
    return document.body.dataset.currencySymbol || "₹";
  };

  const formatMoney = (value) => {
    const num = Number(value || 0);
    const sym = getCurrencySymbol();
    const abs = Math.abs(num).toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    return num < 0 ? `-${sym}${abs}` : `${sym}${abs}`;
  };

  const escapeHtml = (unsafe) => {
    return String(unsafe ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  };

  const showToast = (message, type = "success") => {
    const container = document.getElementById("fpToastContainer");
    if (!container) return;
    const bgMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${bgMap[type] || "text-bg-primary"} border-0 mb-2`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body">${escapeHtml(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
      </div>
    `;
    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 3800 });
    toast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
  };

  const api = async (url, options = {}) => {
    const method = (options.method || "GET").toUpperCase();
    const headers = {
      Accept: "application/json",
      ...(options.headers || {}),
    };
    if (options.body && !(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      headers["X-CSRFToken"] = getCsrfToken();
    }
    const resp = await fetch(url, {
      ...options,
      method,
      headers,
      credentials: "same-origin",
      body: options.body && typeof options.body !== "string" && !(options.body instanceof FormData)
        ? JSON.stringify(options.body)
        : options.body,
    });
    const data = await resp.json().catch(() => ({ success: false, message: "Unexpected server response." }));
    if (!resp.ok || data.success === false) {
      throw new Error(data.message || `Request failed (${resp.status})`);
    }
    return data;
  };

  const setTheme = (theme, persist = false) => {
    const resolved = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", resolved);
    localStorage.setItem("fp_theme", resolved);
    const icon = document.getElementById("themeToggleIcon");
    if (icon) {
      icon.className = resolved === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    }
    if (persist && document.body.dataset.authenticated === "true") {
      api("/api/auth/profile", { method: "PUT", body: { theme: resolved } }).catch(() => {});
    }
  };

  const initChrome = () => {
    // Theme initialization
    const serverTheme = document.body.dataset.theme;
    const savedTheme = localStorage.getItem("fp_theme") || serverTheme || "light";
    setTheme(savedTheme, false);

    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        setTheme(current === "dark" ? "light" : "dark", true);
      });
    }

    // Mobile sidebar toggle
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const closeSidebar = () => {
      sidebar?.classList.remove("show");
      backdrop?.classList.remove("show");
    };
    toggleBtn?.addEventListener("click", () => {
      sidebar?.classList.toggle("show");
      backdrop?.classList.toggle("show");
    });
    backdrop?.addEventListener("click", closeSidebar);

    // Logout handler
    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async (e) => {
        e.preventDefault();
        try {
          await api("/api/auth/logout", { method: "POST" });
          window.location.href = "/login";
        } catch (err) {
          showToast(err.message, "danger");
        }
      });
    }

    // Notification badge loader
    if (document.body.dataset.authenticated === "true") {
      loadNotificationBadge();
    }
  };

  const loadNotificationBadge = async () => {
    try {
      const res = await api("/api/notifications?unread=true");
      const count = res.data.unread_count || 0;
      const badge = document.getElementById("navUnreadBadge");
      const sideBadge = document.getElementById("sideUnreadBadge");
      [badge, sideBadge].forEach((el) => {
        if (!el) return;
        el.textContent = count;
        el.classList.toggle("d-none", count === 0);
      });

      const listEl = document.getElementById("navNotifDropdownList");
      if (listEl) {
        const items = (res.data.items || []).slice(0, 5);
        if (!items.length) {
          listEl.innerHTML = `<div class="px-3 py-3 text-center text-muted-fp small">No unread notifications</div>`;
        } else {
          listEl.innerHTML = items
            .map(
              (n) => `
              <a href="/notifications" class="dropdown-item py-2 border-bottom text-wrap">
                <div class="fw-semibold small">${escapeHtml(n.title)}</div>
                <div class="text-muted-fp" style="font-size:0.78rem;">${escapeHtml(n.message).slice(0, 90)}</div>
              </a>`
            )
            .join("");
        }
      }
    } catch (_) {}
  };

  document.addEventListener("DOMContentLoaded", initChrome);

  return {
    api,
    formatMoney,
    escapeHtml,
    showToast,
    setTheme,
    loadNotificationBadge,
    getCurrencySymbol,
  };
})();
