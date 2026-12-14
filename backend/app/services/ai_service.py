import calendar
import json
import math
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import requests
from flask import current_app

from app.extensions import db
from app.models import AIInsight, Budget, SavingsGoal, Transaction, User
from app.services.finance_service import _q, calculate_financial_summary


def _get_currency_symbol(user_id: int) -> str:
    user = db.session.get(User, user_id)
    if user and user.settings:
        return user.settings.currency_symbol or "₹"
    return "₹"


def _monthly_series(user_id: int, months_back: int = 6) -> list[dict]:
    today = date.today()
    months = []
    y, m = today.year, today.month
    for _ in range(months_back):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    start = date(months[0][0], months[0][1], 1)
    end = date(months[-1][0], months[-1][1], calendar.monthrange(months[-1][0], months[-1][1])[1])
    txs = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
    ).all()

    buckets = {(yr, mo): {"income": Decimal("0.00"), "expense": Decimal("0.00"), "count": 0} for yr, mo in months}
    for tx in txs:
        key = (tx.transaction_date.year, tx.transaction_date.month)
        if key in buckets:
            buckets[key][tx.transaction_type] += _q(tx.amount)
            buckets[key]["count"] += 1

    series = []
    for yr, mo in months:
        inc = buckets[(yr, mo)]["income"]
        exp = buckets[(yr, mo)]["expense"]
        series.append(
            {
                "year": yr,
                "month": mo,
                "label": f"{calendar.month_abbr[mo]} {yr}",
                "income": float(inc),
                "expense": float(exp),
                "net": float(inc - exp),
                "count": buckets[(yr, mo)]["count"],
            }
        )
    return series


def _weighted_forecast(values: list[float]) -> tuple[float, str]:
    non_zero = [v for v in values if v > 0]
    if not non_zero:
        return 0.0, "insufficient_data"
    if len(non_zero) == 1:
        return round(non_zero[0], 2), "low"

    # Weighted moving average + subtle linear trend
    weights = list(range(1, len(non_zero) + 1))
    wma = sum(v * w for v, w in zip(non_zero, weights)) / sum(weights)

    if len(non_zero) >= 3:
        n = len(non_zero)
        xs = list(range(n))
        mean_x = sum(xs) / n
        mean_y = sum(non_zero) / n
        denom = sum((x - mean_x) ** 2 for x in xs)
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, non_zero)) / denom if denom > 0 else 0.0
        trend_next = mean_y + slope * n
        blended = max(0.0, 0.65 * wma + 0.35 * trend_next)
        confidence = "moderate" if n < 5 else "high"
        return round(blended, 2), confidence

    return round(wma, 2), "low"


def predict_expenses_and_revenue(user_id: int, horizon_months: int = 1) -> dict:
    horizon_months = max(1, min(int(horizon_months or 1), 6))
    series = _monthly_series(user_id, months_back=6)
    active_months = [m for m in series if m["count"] > 0]

    if len(active_months) == 0:
        return {
            "is_estimate": True,
            "has_sufficient_data": False,
            "confidence": "none",
            "message": "Insufficient historical data. Record income and expenses to unlock statistical forecasts.",
            "predictions": [],
            "provider": "statistical_fallback",
        }

    exp_vals = [m["expense"] for m in active_months]
    inc_vals = [m["income"] for m in active_months]

    next_exp, exp_conf = _weighted_forecast(exp_vals)
    next_inc, inc_conf = _weighted_forecast(inc_vals)

    # Category-level expense estimates from last 90 days
    today = date.today()
    ninety_days_ago = today - timedelta(days=90)
    recent_expenses = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "expense",
        Transaction.transaction_date >= ninety_days_ago,
    ).all()
    cat_totals = defaultdict(Decimal)
    months_observed = max(1, len(active_months[-3:]))
    for tx in recent_expenses:
        cat_totals[tx.category_name] += _q(tx.amount)

    category_estimates = sorted(
        [
            {
                "category": cat,
                "estimated_monthly": round(float(total) / months_observed, 2),
            }
            for cat, total in cat_totals.items()
        ],
        key=lambda x: x["estimated_monthly"],
        reverse=True,
    )[:6]

    predictions = []
    cur_y, cur_m = today.year, today.month
    for step in range(1, horizon_months + 1):
        m = cur_m + step
        y = cur_y + (m - 1) // 12
        m = ((m - 1) % 12) + 1
        predictions.append(
            {
                "month": m,
                "year": y,
                "label": f"{calendar.month_abbr[m]} {y}",
                "estimated_income": next_inc,
                "estimated_expenses": next_exp,
                "estimated_net_savings": round(next_inc - next_exp, 2),
                "is_estimate": True,
            }
        )

    confidence = "low" if len(active_months) < 3 else ("moderate" if len(active_months) < 5 else "high")
    disclaimer = (
        f"Estimated forecast based on {len(active_months)} month(s) of recorded transactions. "
        "Predictions are statistical estimates, not guarantees."
    )
    if len(active_months) < 2:
        disclaimer = (
            "Limited historical data (only 1 active month recorded). "
            "Add more months of transactions to improve prediction accuracy."
        )

    return {
        "is_estimate": True,
        "has_sufficient_data": len(active_months) >= 2,
        "active_months_count": len(active_months),
        "confidence": confidence if exp_conf != "none" else inc_conf,
        "disclaimer": disclaimer,
        "predicted_next_month_income": next_inc,
        "predicted_next_month_expenses": next_exp,
        "predicted_next_month_savings": round(next_inc - next_exp, 2),
        "predictions": predictions,
        "category_estimates": category_estimates,
        "provider": "statistical_fallback",
    }


def analyze_spending_and_anomalies(user_id: int) -> dict:
    today = date.today()
    month_start = date(today.year, today.month, 1)
    month_end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])

    summary = calculate_financial_summary(user_id, month_start, month_end)
    month_expenses = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "expense",
        Transaction.transaction_date >= month_start,
        Transaction.transaction_date <= month_end,
    ).all()

    cat_map = defaultdict(Decimal)
    for tx in month_expenses:
        cat_map[tx.category_name] += _q(tx.amount)

    total_exp = _q(summary["total_expenses"])
    top_categories = []
    for cat, amt in sorted(cat_map.items(), key=lambda kv: kv[1], reverse=True):
        share = float((amt / total_exp) * Decimal("100")) if total_exp > Decimal("0.00") else 0.0
        top_categories.append(
            {
                "category": cat,
                "amount": float(amt),
                "share_percent": round(share, 1),
            }
        )

    # Unusual spending detection across all user expenses
    all_expenses = (
        Transaction.query.filter_by(user_id=user_id, transaction_type="expense")
        .order_by(Transaction.transaction_date.desc())
        .limit(200)
        .all()
    )
    by_cat = defaultdict(list)
    for tx in all_expenses:
        by_cat[tx.category_name].append(tx)

    unusual_transactions = []
    for cat, txs in by_cat.items():
        if len(txs) < 3:
            continue
        amounts = [float(t.amount) for t in txs]
        mean = sum(amounts) / len(amounts)
        variance = sum((a - mean) ** 2 for a in amounts) / len(amounts)
        std = math.sqrt(variance)
        threshold = max(mean * 2.0, mean + 2.0 * std)
        for t in txs[:10]:
            amt = float(t.amount)
            if amt > threshold and mean > 0:
                unusual_transactions.append(
                    {
                        "transaction_id": t.id,
                        "title": t.title,
                        "category": cat,
                        "amount": amt,
                        "historical_average": round(mean, 2),
                        "date": t.transaction_date.isoformat(),
                        "ratio": round(amt / mean, 2),
                    }
                )

    # Savings recommendations
    recommendations = []
    sym = _get_currency_symbol(user_id)
    discretionary = {"Shopping", "Entertainment", "Food", "Other"}
    for item in top_categories:
        if item["category"] in discretionary and item["amount"] > 0:
            suggested_cut = round(item["amount"] * 0.15, 2)
            recommendations.append(
                {
                    "category": item["category"],
                    "current_spend": item["amount"],
                    "potential_monthly_savings": suggested_cut,
                    "recommendation": (
                        f"Reducing {item['category']} spending by 15% could save approximately "
                        f"{sym}{suggested_cut:,.2f} this month."
                    ),
                }
            )

    if summary["total_income"] > 0 and summary["savings_rate"] < 20:
        target_20 = round(summary["total_income"] * 0.20, 2)
        recommendations.append(
            {
                "category": "Savings Target",
                "current_spend": summary["total_expenses"],
                "potential_monthly_savings": max(0.0, round(target_20 - summary["net_balance"], 2)),
                "recommendation": (
                    f"Your current savings rate is {summary['savings_rate']}%. "
                    f"Aiming for a 20% savings rate ({sym}{target_20:,.2f}/month) strengthens emergency reserves."
                ),
            }
        )

    goals = SavingsGoal.query.filter_by(user_id=user_id, status="active").all()
    for g in goals:
        rem = float(max(Decimal("0.00"), _q(g.target_amount) - _q(g.saved_amount)))
        if rem > 0 and g.target_date and g.target_date > today:
            months_left = max(1, (g.target_date.year - today.year) * 12 + (g.target_date.month - today.month))
            monthly_needed = round(rem / months_left, 2)
            recommendations.append(
                {
                    "category": f"Goal: {g.title}",
                    "current_spend": 0.0,
                    "potential_monthly_savings": monthly_needed,
                    "recommendation": (
                        f"Allocate {sym}{monthly_needed:,.2f}/month over the next {months_left} month(s) "
                        f"to reach '{g.title}' by {g.target_date.isoformat()}."
                    ),
                }
            )

    return {
        "top_categories": top_categories,
        "unusual_transactions": unusual_transactions[:5],
        "savings_recommendations": recommendations[:5],
    }


def _call_external_llm(prompt: str, context_data: dict) -> tuple[str | None, str, int]:
    provider = (current_app.config.get("AI_PROVIDER") or "fallback").lower()
    system_prompt = (
        "You are a concise, accurate financial analyst assistant. "
        "ONLY cite numbers present in the provided JSON context. "
        "Never invent transactions. Clearly label any forecasts as estimates."
    )
    user_content = f"Verified Financial Data (JSON):\n{json.dumps(context_data, indent=2)}\n\nRequest:\n{prompt}"

    if provider == "openai" and current_app.config.get("OPENAI_API_KEY"):
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {current_app.config['OPENAI_API_KEY']}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": current_app.config.get("OPENAI_MODEL", "gpt-4o-mini"),
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 350,
                },
                timeout=12,
            )
            if resp.status_code == 200:
                payload = resp.json()
                text = payload["choices"][0]["message"]["content"].strip()
                tokens = payload.get("usage", {}).get("total_tokens", 0)
                return text, "openai", int(tokens)
        except Exception:
            pass

    if provider == "gemini" and current_app.config.get("GEMINI_API_KEY"):
        try:
            model = current_app.config.get("GEMINI_MODEL", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = requests.post(
                url,
                params={"key": current_app.config["GEMINI_API_KEY"]},
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_content}"}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 350},
                },
                timeout=12,
            )
            if resp.status_code == 200:
                payload = resp.json()
                text = payload["candidates"][0]["content"]["parts"][0]["text"].strip()
                tokens = payload.get("usageMetadata", {}).get("totalTokenCount", 0)
                return text, "gemini", int(tokens)
        except Exception:
            pass

    return None, "statistical_fallback", 0


def generate_monthly_summary(user_id: int, persist: bool = True) -> dict:
    today = date.today()
    month_start = date(today.year, today.month, 1)
    month_end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    sym = _get_currency_symbol(user_id)

    summary = calculate_financial_summary(user_id, month_start, month_end)
    spending = analyze_spending_and_anomalies(user_id)
    forecast = predict_expenses_and_revenue(user_id, horizon_months=1)

    if summary["transaction_count"] == 0:
        narrative = (
            f"No transactions have been recorded yet for {calendar.month_name[today.month]} {today.year}. "
            "Add your income and expense entries to receive personalized AI insights and forecasts."
        )
        provider = "statistical_fallback"
        tokens_used = 0
    else:
        top_cat = spending["top_categories"][0] if spending["top_categories"] else None
        context_data = {
            "currency": sym,
            "month": f"{calendar.month_name[today.month]} {today.year}",
            "summary": summary,
            "top_expense_category": top_cat,
            "forecast_estimate": {
                "income": forecast.get("predicted_next_month_income", 0),
                "expenses": forecast.get("predicted_next_month_expenses", 0),
                "is_estimate": True,
            },
        }
        llm_text, provider, tokens_used = _call_external_llm(
            "Write a concise 3-sentence monthly financial summary highlighting income, expenses, net balance, top category, and next-month estimate.",
            context_data,
        )
        if llm_text:
            narrative = llm_text
        else:
            top_line = (
                f" Your highest spending category is {top_cat['category']} at {sym}{top_cat['amount']:,.2f} "
                f"({top_cat['share_percent']}% of expenses)."
                if top_cat
                else ""
            )
            budget_line = ""
            if summary["monthly_budget"] > 0:
                budget_line = (
                    f" You have used {summary['budget_utilization_percent']}% of your "
                    f"{sym}{summary['monthly_budget']:,.2f} monthly budget."
                )
            narrative = (
                f"In {calendar.month_name[today.month]} {today.year}, you recorded {sym}{summary['total_income']:,.2f} "
                f"in income and {sym}{summary['total_expenses']:,.2f} in expenses, leaving a net balance of "
                f"{sym}{summary['net_balance']:,.2f} (savings rate: {summary['savings_rate']}%)."
                f"{top_line}{budget_line} "
                f"Estimated next-month expenses: {sym}{forecast.get('predicted_next_month_expenses', 0):,.2f} (estimate)."
            )

    result = {
        "monthly_summary": narrative,
        "provider": provider,
        "tokens_used": tokens_used,
        "summary": summary,
        "spending_analysis": spending,
        "forecast": forecast,
    }

    if persist:
        insight = AIInsight(
            user_id=user_id,
            insight_type="monthly_summary",
            title=f"{calendar.month_name[today.month]} {today.year} Financial Summary",
            summary=narrative,
            details_json={"top_categories": spending["top_categories"][:5], "forecast": forecast},
            provider=provider,
            tokens_used=tokens_used,
            period_start=month_start,
            period_end=month_end,
        )
        db.session.add(insight)
        db.session.commit()

    return result


def answer_chat_question(user_id: int, question: str) -> dict:
    q = (question or "").strip()
    if not q:
        raise ValueError("Please enter a financial question.")

    today = date.today()
    month_start = date(today.year, today.month, 1)
    month_end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    sym = _get_currency_symbol(user_id)

    summary = calculate_financial_summary(user_id, month_start, month_end)
    spending = analyze_spending_and_anomalies(user_id)
    forecast = predict_expenses_and_revenue(user_id, horizon_months=1)
    goals = [g.to_dict() for g in SavingsGoal.query.filter_by(user_id=user_id).all()]
    budgets = Budget.query.filter_by(user_id=user_id, year=today.year, month=today.month).all()

    context_data = {
        "currency": sym,
        "current_month": f"{calendar.month_name[today.month]} {today.year}",
        "summary": summary,
        "top_categories": spending["top_categories"],
        "unusual_transactions": spending["unusual_transactions"],
        "savings_recommendations": spending["savings_recommendations"],
        "forecast_estimate": forecast,
        "savings_goals": goals,
        "budget_count": len(budgets),
    }

    llm_answer, provider, tokens_used = _call_external_llm(q, context_data)
    if llm_answer:
        answer = llm_answer
    else:
        ql = q.lower()
        top_cats = spending["top_categories"]

        # Category-specific reduction check
        matched_cat = None
        for c in top_cats:
            if c["category"].lower() in ql:
                matched_cat = c
                break

        if any(w in ql for w in ["predict", "forecast", "next month", "future"]):
            if not forecast.get("predictions"):
                answer = forecast["message"]
            else:
                p0 = forecast["predictions"][0]
                answer = (
                    f"Based on your recorded history ({forecast['active_months_count']} active month(s)), "
                    f"your estimated expenses for {p0['label']} are {sym}{p0['estimated_expenses']:,.2f} and "
                    f"estimated income is {sym}{p0['estimated_income']:,.2f} "
                    f"(estimated net savings: {sym}{p0['estimated_net_savings']:,.2f}). "
                    f"Note: {forecast['disclaimer']}"
                )
        elif any(w in ql for w in ["biggest", "highest", "most", "top category", "where"]):
            if not top_cats:
                answer = f"You have not recorded any expenses for {calendar.month_name[today.month]} {today.year} yet."
            else:
                top = top_cats[0]
                answer = (
                    f"Your biggest expense category this month is {top['category']}, totaling "
                    f"{sym}{top['amount']:,.2f} ({top['share_percent']}% of your {sym}{summary['total_expenses']:,.2f} monthly expenses)."
                )
        elif any(w in ql for w in ["reduce", "cut", "lower"]) and matched_cat:
            cut_15 = round(matched_cat["amount"] * 0.15, 2)
            cut_25 = round(matched_cat["amount"] * 0.25, 2)
            answer = (
                f"You have spent {sym}{matched_cat['amount']:,.2f} on {matched_cat['category']} this month "
                f"({matched_cat['share_percent']}% of expenses). Trimming it by 15%-25% would save "
                f"{sym}{cut_15:,.2f} to {sym}{cut_25:,.2f} per month."
            )
        elif any(w in ql for w in ["goal", "reach", "laptop", "how much income"]):
            active_goals = [g for g in goals if g["remaining_amount"] > 0]
            if not active_goals:
                answer = (
                    f"You currently have {sym}{summary['total_savings']:,.2f} saved across your goals, "
                    "with no remaining active target balance."
                )
            else:
                g0 = active_goals[0]
                rem = g0["remaining_amount"]
                monthly_net = summary["net_balance"]
                if g0["target_date"]:
                    td = date.fromisoformat(g0["target_date"])
                    m_left = max(1, (td.year - today.year) * 12 + (td.month - today.month))
                    req_monthly_save = round(rem / m_left, 2)
                    extra_income = max(0.0, round(req_monthly_save - max(0.0, monthly_net), 2))
                    answer = (
                        f"For your goal '{g0['title']}', you have saved {sym}{g0['saved_amount']:,.2f} of "
                        f"{sym}{g0['target_amount']:,.2f} ({sym}{rem:,.2f} remaining). "
                        f"To reach it by {g0['target_date']}, you need to save about {sym}{req_monthly_save:,.2f}/month. "
                        f"With your current monthly net balance of {sym}{monthly_net:,.2f}, "
                        + (
                            f"you are on pace without extra income."
                            if extra_income == 0
                            else f"you would need approximately {sym}{extra_income:,.2f}/month in additional income or expense cuts (estimate)."
                        )
                    )
                else:
                    answer = (
                        f"For '{g0['title']}', {sym}{rem:,.2f} remains to reach your {sym}{g0['target_amount']:,.2f} target. "
                        f"At your current monthly net balance of {sym}{monthly_net:,.2f}, "
                        + (
                            f"it would take roughly {math.ceil(rem / monthly_net)} month(s) (estimate)."
                            if monthly_net > 0
                            else "increasing income or reducing expenses is needed to generate positive monthly savings."
                        )
                    )
        elif any(w in ql for w in ["save", "saved", "savings"]):
            answer = (
                f"This month your net balance (income minus expenses) is {sym}{summary['net_balance']:,.2f} "
                f"on {sym}{summary['total_income']:,.2f} income (savings rate: {summary['savings_rate']}%). "
                f"Across your dedicated Savings Goals, you have accumulated {sym}{summary['total_savings']:,.2f}."
            )
        elif any(w in ql for w in ["spend", "spent", "expense", "expenses"]):
            answer = (
                f"This month ({calendar.month_name[today.month]} {today.year}), you have spent "
                f"{sym}{summary['total_expenses']:,.2f} across {len(top_cats)} category(ies), against "
                f"{sym}{summary['total_income']:,.2f} in income."
            )
        elif any(w in ql for w in ["income", "earn", "revenue"]):
            answer = (
                f"Your recorded income for {calendar.month_name[today.month]} {today.year} is "
                f"{sym}{summary['total_income']:,.2f}, with a net balance of {sym}{summary['net_balance']:,.2f}."
            )
        elif any(w in ql for w in ["unusual", "anomaly", "spike"]):
            if spending["unusual_transactions"]:
                u = spending["unusual_transactions"][0]
                answer = (
                    f"Detected an unusual {u['category']} expense: '{u['title']}' for {sym}{u['amount']:,.2f} "
                    f"on {u['date']} ({u['ratio']}x your historical average of {sym}{u['historical_average']:,.2f})."
                )
            else:
                answer = "No unusual spending spikes were detected compared to your historical category averages."
        else:
            answer = (
                f"Here is your {calendar.month_name[today.month]} {today.year} snapshot: "
                f"Income {sym}{summary['total_income']:,.2f}, Expenses {sym}{summary['total_expenses']:,.2f}, "
                f"Net Balance {sym}{summary['net_balance']:,.2f} ({summary['savings_rate']}% savings rate). "
                "Ask me about spending by category, savings goals, unusual expenses, or next-month forecasts."
            )

    chat_record = AIInsight(
        user_id=user_id,
        insight_type="chat",
        title=re.sub(r"\s+", " ", q)[:160],
        summary=answer,
        details_json={"question": q},
        provider=provider,
        tokens_used=tokens_used,
        period_start=month_start,
        period_end=month_end,
    )
    db.session.add(chat_record)
    db.session.commit()

    return {
        "question": q,
        "answer": answer,
        "provider": provider,
        "tokens_used": tokens_used,
        "is_estimate": "estimate" in answer.lower(),
    }
