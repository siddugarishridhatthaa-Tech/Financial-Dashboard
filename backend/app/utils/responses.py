from flask import jsonify


def success_response(data=None, message: str = "Success", status_code: int = 200, meta: dict | None = None):
    payload = {
        "success": True,
        "message": message,
        "data": data if data is not None else {},
    }
    if meta is not None:
        payload["meta"] = meta
    return jsonify(payload), status_code


def error_response(message: str = "An error occurred", status_code: int = 400, errors=None):
    payload = {
        "success": False,
        "message": message,
    }
    if errors is not None:
        payload["errors"] = errors
    return jsonify(payload), status_code
