(() => {
  let activePeriod = "this_month";
  let trendChart = null;
  let categoryChart = null;
  let cashFlowChart = null;
  let savingsChart = null;

  const { api, formatMoney, escapeHtml, showToast } = window.FinPulse;

  const buildQueryString = () => {
    if (activePeriod === "custom") {
      const s = document.getElementById("dashStartDate").value;
      const e = document.getElementById("dashEndDate").value;
      if (s && e) return `period=custom&start_date=${encodeURIComponent(s)}&end_date=${encodeURIComponent(e)}`;
    }
    return `period=${encodeURIComponent(activePeriod)}`;
  };

  const renderSummary = (data) => {
    const s = data.summary;
    document.getElementById("statIncome").textContent = formatMoney(s.total_income);
    document.getElementById("statExpenses").textContent = formatMoney(s.total_expenses);
    const balEl = document.getElementById("statBalance");
    balEl.textContent = formatMoney(s.net_balance);
    balEl.className = `h4 fw-bold mt-1 mb-0 ${s.net_balance >= 0 ? "text-success" : "text-danger"}`;
    document.getElementById("statSavingsRate").textContent = `${s.savings_rate}%`;
    document.getElementById("statTotalSavings").textContent = formatMoney(s.total_savings);
    document.getElementById("statBudget").textContent = formatMoney(s.monthly_budget);
    document.getElementById("statBudgetPct").textContent = `${s.budget_utilization_percent}%`;
    const remEl = document.getElementById("statBudgetRem");
    remEl.textContent = formatMoney(s.budget_remaining);
    remEl.className = `h4 fw-bold mt-1 mb-0 ${s.budget_remaining >= 0 ? "text-success" : "text-danger"}`;
    document.getElementById("statBizProfit").textContent = formatMoney(s.business_profit);
    document.getElementById("activeRangeLabel").textContent = `${s.period.start_date} to ${s.period.end_date}`;

    // Recent Transactions
    const tbody = document.getElementById("recentTransactionsBody");
    const txs = data.recent_transactions || [];
    if (!txs.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted-fp py-4">No transactions recorded yet.</td></tr>`;
    } else {
      tbody.innerHTML = txs
        .map(
          (tx) => `
          <tr>
            <td>${escapeHtml(tx.date)}</td>
            <td class="fw-semibold">${escapeHtml(tx.title)}</td>
            <td><span class="badge text-bg-light border">${escapeHtml(tx.category)}</span></td>
            <td class="text-muted-fp">${escapeHtml(tx.payment_method)}</td>
            <td class="text-end fw-bold ${tx.transaction_type === "income" ? "text-success" : "text-danger"}">
              ${tx.transaction_type === "income" ? "+" : "-"}${formatMoney(tx.amount)}
            </td>
          </tr>`
        )
        .join("");
    }

    // AI Summary
    const ai = data.ai_insights || {};
    document.getElementById("dashAiSummary").textContent = ai.summary_text || "No insights yet.";
    const fc = ai.forecast || {};
    const fcEl = document.getElementById("dashAiForecast");
    if (fc.predictions && fc.predictions.length) {
      const p0 = fc.predictions[0];
      fcEl.innerHTML = `<strong>Next Month Estimate (${escapeHtml(p0.label)}):</strong> Income ${formatMoney(p0.estimated_income)} | Expenses ${formatMoney(p0.estimated_expenses)} <span class="badge text-bg-secondary ms-1">Estimate</span>`;
    } else {
      fcEl.textContent = fc.message || "Add monthly transactions to unlock expense and revenue forecasts.";
    }

    // Upcoming Bills
    const billsEl = document.getElementById("upcomingBillsList");
    const bills = data.upcoming_bills || [];
    if (!bills.length) {
      billsEl.innerHTML = `<div class="text-muted-fp py-2">No upcoming recurring bills scheduled.</div>`;
    } else {
      billsEl.innerHTML = bills
        .map(
          (b) => `
          <div class="d-flex justify-content-between align-items-center py-2 border-bottom">
            <div>
              <div class="fw-semibold">${escapeHtml(b.title)}</div>
              <div class="text-muted-fp" style="font-size:0.78rem;">Due ${escapeHtml(b.next_due_date)} · ${escapeHtml(b.frequency)}</div>
            </div>
            <div class="d-flex align-items-center gap-2">
              <span class="fw-bold text-danger">${formatMoney(b.amount)}</span>
              <button class="btn btn-sm btn-outline-danger py-0 px-1 del-bill-btn" data-id="${b.id}" title="Remove bill"><i class="bi bi-x"></i></button>
            </div>
          </div>`
        )
        .join("");
      billsEl.querySelectorAll(".del-bill-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api(`/api/recurring/${btn.dataset.id}`, { method: "DELETE" });
            showToast("Scheduled bill removed.");
            loadDashboard();
          } catch (err) {
            showToast(err.message, "danger");
          }
        });
      });
    }

    // Budgets
    const budgetEl = document.getElementById("dashBudgetProgress");
    const budgets = data.budgets || [];
    if (!budgets.length) {
      budgetEl.innerHTML = `<div class="text-muted-fp small">No budgets set for this month. <a href="/budgets">Create a budget</a>.</div>`;
    } else {
      budgetEl.innerHTML = budgets
        .map((b) => {
          const pct = Math.min(100, b.utilization_percent);
          const barClass =
            b.utilization_percent > 100
              ? "bg-danger"
              : b.utilization_percent >= 80
              ? "bg-warning"
              : "bg-success";
          return `
            <div class="mb-3">
              <div class="d-flex justify-content-between small mb-1">
                <span class="fw-semibold">${escapeHtml(b.category)}</span>
                <span>${formatMoney(b.spent)} / ${formatMoney(b.amount)} (${b.utilization_percent}%)</span>
              </div>
              <div class="progress" style="height:8px;">
                <div class="progress-bar ${barClass}" style="width:${pct}%"></div>
              </div>
            </div>`;
        })
        .join("");
    }

    // Savings Goals
    const goalsEl = document.getElementById("dashGoalsList");
    const goals = data.savings_goals || [];
    if (!goals.length) {
      goalsEl.innerHTML = `<div class="text-muted-fp small">No savings goals yet. <a href="/savings">Create a goal</a>.</div>`;
    } else {
      goalsEl.innerHTML = goals
        .map(
          (g) => `
          <div class="mb-3">
            <div class="d-flex justify-content-between small mb-1">
              <span class="fw-semibold">${escapeHtml(g.title)}</span>
              <span>${formatMoney(g.saved_amount)} / ${formatMoney(g.target_amount)} (${g.progress_percent}%)</span>
            </div>
            <div class="progress" style="height:8px;">
              <div class="progress-bar bg-primary" style="width:${Math.min(100, g.progress_percent)}%"></div>
            </div>
          </div>`
        )
        .join("");
    }
  };

  const renderCharts = (data) => {
    const trends = data.monthly_trends;
    const catExp = data.expense_by_category || [];

    if (trendChart) trendChart.destroy();
    trendChart = new Chart(document.getElementById("incomeExpenseTrendChart"), {
      type: "bar",
      data: {
        labels: trends.labels,
        datasets: [
          { label: "Income", data: trends.income, backgroundColor: "#16A34A", borderRadius: 6 },
          { label: "Expenses", data: trends.expenses, backgroundColor: "#DC2626", borderRadius: 6 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "top" } },
      },
    });

    if (categoryChart) categoryChart.destroy();
    const palette = ["#1D4ED8", "#0EA5E9", "#16A34A", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899", "#64748B"];
    categoryChart = new Chart(document.getElementById("categoryExpenseChart"), {
      type: "doughnut",
      data: {
        labels: catExp.length ? catExp.map((c) => c.category) : ["No Expenses"],
        datasets: [
          {
            data: catExp.length ? catExp.map((c) => c.amount) : [1],
            backgroundColor: catExp.length ? palette : ["#CBD5E1"],
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
    });

    if (cashFlowChart) cashFlowChart.destroy();
    cashFlowChart = new Chart(document.getElementById("cashFlowChart"), {
      type: "line",
      data: {
        labels: trends.labels,
        datasets: [
          {
            label: "Net Cash Flow",
            data: trends.net_cash_flow,
            borderColor: "#1D4ED8",
            backgroundColor: "rgba(29, 78, 216, 0.12)",
            fill: true,
            tension: 0.35,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    });

    if (savingsChart) savingsChart.destroy();
    savingsChart = new Chart(document.getElementById("savingsGrowthChart"), {
      type: "line",
      data: {
        labels: trends.labels,
        datasets: [
          {
            label: "Cumulative Savings",
            data: trends.savings_growth,
            borderColor: "#0F766E",
            backgroundColor: "rgba(15, 118, 110, 0.14)",
            fill: true,
            tension: 0.35,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    });
  };

  const loadDashboard = async () => {
    const qs = buildQueryString();
    try {
      const [sumRes, chartRes] = await Promise.all([
        api(`/api/dashboard/summary?${qs}`),
        api(`/api/dashboard/charts?${qs}`),
      ]);
      renderSummary(sumRes.data);
      renderCharts(chartRes.data);
    } catch (err) {
      showToast(err.message, "danger");
    }
  };

  document.addEventListener("DOMContentLoaded", () => {
    const buttons = document.querySelectorAll("#periodFilterGroup button");
    const customBox = document.getElementById("customRangeInputs");

    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        buttons.forEach((b) => {
          b.classList.remove("btn-primary", "active");
          b.classList.add("btn-outline-primary");
        });
        btn.classList.remove("btn-outline-primary");
        btn.classList.add("btn-primary", "active");
        activePeriod = btn.dataset.period;
        if (activePeriod === "custom") {
          customBox.classList.remove("d-none");
          customBox.classList.add("d-flex");
        } else {
          customBox.classList.add("d-none");
          customBox.classList.remove("d-flex");
          loadDashboard();
        }
      });
    });

    document.getElementById("applyCustomRangeBtn").addEventListener("click", loadDashboard);

    document.getElementById("addBillForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/recurring", {
          method: "POST",
          body: {
            transaction_type: "expense",
            title: document.getElementById("billTitle").value.trim(),
            category: document.getElementById("billCategory").value.trim(),
            amount: document.getElementById("billAmount").value,
            next_due_date: document.getElementById("billDueDate").value,
            frequency: document.getElementById("billFrequency").value,
          },
        });
        bootstrap.Modal.getInstance(document.getElementById("addBillModal"))?.hide();
        e.target.reset();
        showToast("Upcoming bill scheduled.");
        loadDashboard();
      } catch (err) {
        showToast(err.message, "danger");
      }
    });

    loadDashboard();
  });
})();
