(() => {
  const cfg = window.TX_CONFIG;
  const { api, formatMoney, escapeHtml, showToast, loadNotificationBadge } = window.FinPulse;
  let currentPage = 1;
  let txModal = null;

  const loadCategories = async () => {
    const res = await api(`${cfg.endpoint}/categories`);
    const cats = res.data.categories || [];
    const filterSel = document.getElementById("txFilterCategory");
    const formSel = document.getElementById("txCategory");
    cats.forEach((c) => {
      filterSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`);
      formSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`);
    });
  };

  const loadTransactions = async (page = 1) => {
    currentPage = page;
    const params = new URLSearchParams({ page, per_page: 15 });
    const q = document.getElementById("txSearch").value.trim();
    const cat = document.getElementById("txFilterCategory").value;
    const start = document.getElementById("txStartDate").value;
    const end = document.getElementById("txEndDate").value;
    const [sortBy, sortDir] = document.getElementById("txSortBy").value.split(":");

    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    if (start) params.set("start_date", start);
    if (end) params.set("end_date", end);
    params.set("sort_by", sortBy);
    params.set("sort_dir", sortDir);

    try {
      const res = await api(`${cfg.endpoint}?${params.toString()}`);
      document.getElementById("txFilteredTotal").textContent = formatMoney(res.data.total_amount);
      const items = res.data.items || [];
      const tbody = document.getElementById("txTableBody");

      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="text-center py-4 text-muted-fp">No ${cfg.label.toLowerCase()} records match your filters.</td></tr>`;
      } else {
        tbody.innerHTML = items
          .map(
            (tx) => `
            <tr>
              <td>${escapeHtml(tx.date)}</td>
              <td class="fw-semibold">${escapeHtml(tx.title)}</td>
              <td><span class="badge text-bg-light border">${escapeHtml(tx.category)}</span></td>
              <td>${escapeHtml(tx.payment_method)}</td>
              <td class="text-muted-fp text-truncate" style="max-width:220px;">${escapeHtml(tx.description || "-")}</td>
              <td class="text-end fw-bold ${cfg.type === "income" ? "text-success" : "text-danger"}">${formatMoney(tx.amount)}</td>
              <td class="text-end">
                <button class="btn btn-sm btn-outline-primary me-1 edit-tx-btn" data-tx='${escapeHtml(JSON.stringify(tx))}'>
                  <i class="bi bi-pencil"></i>
                </button>
                <button class="btn btn-sm btn-outline-danger delete-tx-btn" data-id="${tx.id}">
                  <i class="bi bi-trash"></i>
                </button>
              </td>
            </tr>`
          )
          .join("");
      }

      const meta = res.meta || { page: 1, pages: 1, total: items.length };
      document.getElementById("txPaginationInfo").textContent = `Showing page ${meta.page} of ${Math.max(1, meta.pages)} (${meta.total} records)`;
      const pagBtns = document.getElementById("txPaginationBtns");
      pagBtns.innerHTML = "";
      for (let p = 1; p <= Math.max(1, meta.pages); p++) {
        const b = document.createElement("button");
        b.className = `btn ${p === meta.page ? "btn-primary" : "btn-outline-secondary"}`;
        b.textContent = p;
        b.addEventListener("click", () => loadTransactions(p));
        pagBtns.appendChild(b);
      }

      tbody.querySelectorAll(".edit-tx-btn").forEach((btn) => {
        btn.addEventListener("click", () => openEditModal(JSON.parse(btn.dataset.tx)));
      });
      tbody.querySelectorAll(".delete-tx-btn").forEach((btn) => {
        btn.addEventListener("click", () => deleteTransaction(btn.dataset.id));
      });
    } catch (err) {
      showToast(err.message, "danger");
    }
  };

  const openAddModal = () => {
    document.getElementById("txForm").reset();
    document.getElementById("txId").value = "";
    document.getElementById("txDate").value = new Date().toISOString().slice(0, 10);
    document.getElementById("txModalTitle").textContent = `Add ${cfg.label}`;
    txModal.show();
  };

  const openEditModal = (tx) => {
    document.getElementById("txId").value = tx.id;
    document.getElementById("txTitle").value = tx.title;
    document.getElementById("txAmount").value = tx.amount;
    document.getElementById("txDate").value = tx.date;
    document.getElementById("txCategory").value = tx.category;
    document.getElementById("txMethod").value = tx.payment_method;
    document.getElementById("txDescription").value = tx.description || "";
    document.getElementById("txIsBusiness").checked = Boolean(tx.is_business);
    document.getElementById("txModalTitle").textContent = `Edit ${cfg.label}`;
    txModal.show();
  };

  const deleteTransaction = async (id) => {
    if (!confirm(`Delete this ${cfg.label.toLowerCase()} record?`)) return;
    try {
      await api(`${cfg.endpoint}/${id}`, { method: "DELETE" });
      showToast(`${cfg.label} deleted.`);
      loadTransactions(currentPage);
    } catch (err) {
      showToast(err.message, "danger");
    }
  };

  document.addEventListener("DOMContentLoaded", async () => {
    txModal = new bootstrap.Modal(document.getElementById("txModal"));
    await loadCategories();
    await loadTransactions(1);

    document.getElementById("openAddTxBtn").addEventListener("click", openAddModal);

    ["txSearch", "txFilterCategory", "txStartDate", "txEndDate", "txSortBy"].forEach((id) => {
      document.getElementById(id).addEventListener("change", () => loadTransactions(1));
    });
    document.getElementById("txSearch").addEventListener("keyup", (e) => {
      if (e.key === "Enter") loadTransactions(1);
    });
    document.getElementById("txResetFilters").addEventListener("click", () => {
      document.getElementById("txSearch").value = "";
      document.getElementById("txFilterCategory").value = "";
      document.getElementById("txStartDate").value = "";
      document.getElementById("txEndDate").value = "";
      document.getElementById("txSortBy").value = "date:desc";
      loadTransactions(1);
    });

    document.getElementById("txForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("txId").value;
      const body = {
        title: document.getElementById("txTitle").value.trim(),
        amount: document.getElementById("txAmount").value,
        date: document.getElementById("txDate").value,
        category: document.getElementById("txCategory").value,
        payment_method: document.getElementById("txMethod").value,
        description: document.getElementById("txDescription").value.trim(),
        is_business: document.getElementById("txIsBusiness").checked,
      };
      try {
        const res = await api(id ? `${cfg.endpoint}/${id}` : cfg.endpoint, {
          method: id ? "PUT" : "POST",
          body,
        });
        txModal.hide();
        showToast(res.message);
        if (res.data.triggered_alerts && res.data.triggered_alerts.length) {
          res.data.triggered_alerts.forEach((a) => showToast(a.title, "warning"));
          loadNotificationBadge();
        }
        loadTransactions(currentPage);
      } catch (err) {
        showToast(err.message, "danger");
      }
    });
  });
})();
