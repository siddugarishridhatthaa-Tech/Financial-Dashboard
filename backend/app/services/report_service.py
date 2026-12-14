import calendar
import csv
import io
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.extensions import db
from app.models import SavingsContribution, SavingsGoal, Transaction, User
from app.services.finance_service import _q, calculate_financial_summary
from app.utils.validators import parse_iso_date


ALLOWED_REPORT_TYPES = {
    "daily",
    "weekly",
    "monthly",
    "quarterly",
    "yearly",
    "income",
    "expense",
    "profit_loss",
    "cash_flow",
    "savings",
}


def resolve_report_period(
    report_type: str = "monthly",
    year: int | None = None,
    month: int | None = None,
    quarter: int | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> tuple[date, date, str]:
    today = date.today()
    rt = (report_type or "monthly").strip().lower()
    if rt not in ALLOWED_REPORT_TYPES:
        raise ValueError("Invalid report type requested.")

    if start_date_str and end_date_str:
        s = parse_iso_date(start_date_str, "start_date")
        e = parse_iso_date(end_date_str, "end_date")
        if s > e:
            raise ValueError("start_date cannot be after end_date.")
        return s, e, rt

    y = int(year or today.year)
    m = int(month or today.month)
    m = max(1, min(m, 12))

    if rt == "daily":
        return today, today, "daily"
    if rt == "weekly":
        start = today - timedelta(days=today.weekday())
        return start, today, "weekly"
    if rt == "quarterly":
        q = int(quarter or ((m - 1) // 3 + 1))
        q = max(1, min(q, 4))
        start_m = (q - 1) * 3 + 1
        end_m = start_m + 2
        return date(y, start_m, 1), date(y, end_m, calendar.monthrange(y, end_m)[1]), "quarterly"
    if rt == "yearly":
        return date(y, 1, 1), date(y, 12, 31), "yearly"

    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1]), rt


def build_report_data(
    user_id: int,
    report_type: str = "monthly",
    year: int | None = None,
    month: int | None = None,
    quarter: int | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> dict:
    start_date, end_date, rt = resolve_report_period(
        report_type, year, month, quarter, start_date_str, end_date_str
    )
    user = db.session.get(User, user_id)
    currency_symbol = user.settings.currency_symbol if user and user.settings else "₹"
    currency_code = user.settings.currency_code if user and user.settings else "INR"

    summary = calculate_financial_summary(user_id, start_date, end_date)

    tx_query = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
    )
    if rt == "income":
        tx_query = tx_query.filter(Transaction.transaction_type == "income")
    elif rt == "expense":
        tx_query = tx_query.filter(Transaction.transaction_type == "expense")

    transactions = tx_query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()

    inc_cats = defaultdict(Decimal)
    exp_cats = defaultdict(Decimal)
    monthly_cashflow = defaultdict(lambda: {"income": Decimal("0.00"), "expense": Decimal("0.00")})

    for tx in transactions:
        amt = _q(tx.amount)
        ym = f"{tx.transaction_date.year}-{tx.transaction_date.month:02d}"
        if tx.transaction_type == "income":
            inc_cats[tx.category_name] += amt
            monthly_cashflow[ym]["income"] += amt
        else:
            exp_cats[tx.category_name] += amt
            monthly_cashflow[ym]["expense"] += amt

    income_breakdown = [
        {"category": k, "amount": float(v)}
        for k, v in sorted(inc_cats.items(), key=lambda x: x[1], reverse=True)
    ]
    expense_breakdown = [
        {"category": k, "amount": float(v)}
        for k, v in sorted(exp_cats.items(), key=lambda x: x[1], reverse=True)
    ]
    cashflow_series = [
        {
            "period": ym,
            "income": float(vals["income"]),
            "expense": float(vals["expense"]),
            "net_cash_flow": float(vals["income"] - vals["expense"]),
        }
        for ym, vals in sorted(monthly_cashflow.items())
    ]

    goals = [g.to_dict() for g in SavingsGoal.query.filter_by(user_id=user_id).all()]
    contributions = [
        c.to_dict()
        for c in SavingsContribution.query.filter(
            SavingsContribution.user_id == user_id,
            SavingsContribution.contribution_date >= start_date,
            SavingsContribution.contribution_date <= end_date,
        )
        .order_by(SavingsContribution.contribution_date.desc())
        .all()
    ]

    return {
        "report_type": rt,
        "title": f"{rt.replace('_', ' ').title()} Financial Report",
        "generated_for": user.full_name if user else "User",
        "currency_symbol": currency_symbol,
        "currency_code": currency_code,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "summary": summary,
        "income_breakdown": income_breakdown,
        "expense_breakdown": expense_breakdown,
        "cashflow_series": cashflow_series,
        "savings_goals": goals,
        "savings_contributions": contributions,
        "transactions": [t.to_dict() for t in transactions],
    }


def _pdf_currency(code: str, amount: float) -> str:
    # ReportLab Helvetica lacks the ₹ glyph by default; use currency code prefix (e.g., INR 50,000.00)
    prefix = "INR" if code == "INR" else code
    return f"{prefix} {amount:,.2f}"


def generate_pdf_report(report_data: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    elements = []

    code = report_data.get("currency_code", "INR")
    summary = report_data["summary"]

    elements.append(Paragraph(f"<b>{xml_escape(str(report_data['title']))}</b>", styles["Title"]))
    elements.append(
        Paragraph(
            f"Account: {xml_escape(str(report_data['generated_for']))} &nbsp;|&nbsp; Period: {xml_escape(str(report_data['start_date']))} to {xml_escape(str(report_data['end_date']))}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 10))

    summary_rows = [
        ["Metric", "Value"],
        ["Total Income", _pdf_currency(code, summary["total_income"])],
        ["Total Expenses", _pdf_currency(code, summary["total_expenses"])],
        ["Net Balance", _pdf_currency(code, summary["net_balance"])],
        ["Savings Rate", f"{summary['savings_rate']}%"],
        ["Monthly Budget", _pdf_currency(code, summary["monthly_budget"])],
        ["Budget Remaining", _pdf_currency(code, summary["budget_remaining"])],
        ["Business Profit (Rev - Biz Exp)", _pdf_currency(code, summary["business_profit"])],
    ]
    summary_table = Table(summary_rows, colWidths=[95 * mm, 75 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 14))

    if report_data["expense_breakdown"]:
        elements.append(Paragraph("<b>Expense Breakdown by Category</b>", styles["Heading2"]))
        exp_rows = [["Category", "Amount"]]
        for row in report_data["expense_breakdown"]:
            exp_rows.append([row["category"], _pdf_currency(code, row["amount"])])
        exp_table = Table(exp_rows, colWidths=[95 * mm, 75 * mm])
        exp_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D4ED8")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(exp_table)
        elements.append(Spacer(1, 14))

    elements.append(Paragraph("<b>Transactions</b>", styles["Heading2"]))
    tx_rows = [["Date", "Type", "Category", "Title", "Method", "Amount"]]
    for tx in report_data["transactions"][:150]:
        tx_rows.append(
            [
                tx["date"],
                tx["transaction_type"].title(),
                tx["category"][:22],
                tx["title"][:28],
                tx["payment_method"][:16],
                _pdf_currency(code, tx["amount"]),
            ]
        )
    if len(tx_rows) == 1:
        tx_rows.append(["-", "-", "-", "No transactions in this range", "-", _pdf_currency(code, 0.0)])

    tx_table = Table(tx_rows, colWidths=[24 * mm, 18 * mm, 32 * mm, 46 * mm, 26 * mm, 30 * mm])
    tx_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(tx_table)

    doc.build(elements)
    return buf.getvalue()


def generate_excel_report(report_data: dict) -> bytes:
    wb = Workbook()
    header_fill = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    title_font = Font(size=14, bold=True, color="0F2942")

    # Sheet 1: Summary
    ws1 = wb.active
    ws1.title = "Summary"
    ws1["A1"] = report_data["title"]
    ws1["A1"].font = title_font
    ws1["A2"] = f"Account: {report_data['generated_for']}"
    ws1["A3"] = f"Period: {report_data['start_date']} to {report_data['end_date']}"

    ws1.append([])
    ws1.append(["Metric", "Amount / Value"])
    for cell in ws1[5]:
        cell.fill = header_fill
        cell.font = header_font

    s = report_data["summary"]
    rows = [
        ("Total Income", s["total_income"]),
        ("Total Expenses", s["total_expenses"]),
        ("Net Balance", s["net_balance"]),
        ("Savings Rate (%)", s["savings_rate"]),
        ("Total Goal Savings", s["total_savings"]),
        ("Monthly Budget", s["monthly_budget"]),
        ("Budget Remaining", s["budget_remaining"]),
        ("Business Revenue", s["business_revenue"]),
        ("Business Expenses", s["business_expenses"]),
        ("Business Profit", s["business_profit"]),
    ]
    for label, val in rows:
        ws1.append([label, val])

    # Sheet 2: Category Breakdown
    ws2 = wb.create_sheet("Categories")
    ws2.append(["Type", "Category", "Total Amount"])
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for row in report_data["income_breakdown"]:
        ws2.append(["Income", row["category"], row["amount"]])
    for row in report_data["expense_breakdown"]:
        ws2.append(["Expense", row["category"], row["amount"]])

    # Sheet 3: Transactions
    ws3 = wb.create_sheet("Transactions")
    ws3.append(["ID", "Date", "Type", "Category", "Title", "Amount", "Payment Method", "Description"])
    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
    for tx in report_data["transactions"]:
        ws3.append([
            tx["id"],
            tx["date"],
            tx["transaction_type"],
            tx["category"],
            tx["title"],
            tx["amount"],
            tx["payment_method"],
            tx["description"],
        ])

    for ws in [ws1, ws2, ws3]:
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)
            for c in col:
                c.alignment = Alignment(vertical="center")

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_csv_report(report_data: dict) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Date", "Type", "Category", "Title", "Amount", "Payment Method", "Description"])
    for tx in report_data["transactions"]:
        writer.writerow([
            tx["id"],
            tx["date"],
            tx["transaction_type"],
            tx["category"],
            tx["title"],
            tx["amount_decimal"],
            tx["payment_method"],
            tx["description"],
        ])
    return buf.getvalue().encode("utf-8-sig")
