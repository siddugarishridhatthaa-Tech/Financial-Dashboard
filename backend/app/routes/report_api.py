from flask import Blueprint, Response, request
from flask_login import current_user

from app.services.report_service import (
    build_report_data,
    generate_csv_report,
    generate_excel_report,
    generate_pdf_report,
)
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response

report_api_bp = Blueprint("report_api", __name__, url_prefix="/api/reports")


def _extract_report_params(default_type: str = "monthly"):
    return {
        "report_type": request.args.get("type", default_type),
        "year": request.args.get("year", type=int),
        "month": request.args.get("month", type=int),
        "quarter": request.args.get("quarter", type=int),
        "start_date_str": request.args.get("start_date"),
        "end_date_str": request.args.get("end_date"),
    }


@report_api_bp.get("/monthly")
@active_user_required
def monthly_report():
    try:
        params = _extract_report_params("monthly")
        params["report_type"] = "monthly"
        data = build_report_data(current_user.id, **params)
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response(data, "Monthly report generated.")


@report_api_bp.get("/yearly")
@active_user_required
def yearly_report():
    try:
        params = _extract_report_params("yearly")
        params["report_type"] = "yearly"
        data = build_report_data(current_user.id, **params)
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response(data, "Yearly report generated.")


@report_api_bp.get("/generate")
@active_user_required
def generate_report():
    try:
        params = _extract_report_params("monthly")
        data = build_report_data(current_user.id, **params)
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response(data, "Report generated.")


@report_api_bp.get("/export/pdf")
@active_user_required
def export_pdf():
    try:
        params = _extract_report_params("monthly")
        data = build_report_data(current_user.id, **params)
        pdf_bytes = generate_pdf_report(data)
    except ValueError as exc:
        return error_response(str(exc), 400)

    filename = f"finpulse_{data['report_type']}_report_{data['start_date']}_{data['end_date']}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@report_api_bp.get("/export/excel")
@active_user_required
def export_excel():
    try:
        params = _extract_report_params("monthly")
        data = build_report_data(current_user.id, **params)
        xlsx_bytes = generate_excel_report(data)
    except ValueError as exc:
        return error_response(str(exc), 400)

    filename = f"finpulse_{data['report_type']}_report_{data['start_date']}_{data['end_date']}.xlsx"
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@report_api_bp.get("/export/csv")
@active_user_required
def export_csv():
    try:
        params = _extract_report_params("monthly")
        data = build_report_data(current_user.id, **params)
        csv_bytes = generate_csv_report(data)
    except ValueError as exc:
        return error_response(str(exc), 400)

    filename = f"finpulse_{data['report_type']}_report_{data['start_date']}_{data['end_date']}.csv"
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
