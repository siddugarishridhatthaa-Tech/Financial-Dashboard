from datetime import datetime, timezone

from flask import Blueprint, request
from flask_login import current_user

from app.extensions import db
from app.models import Notification
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response

notification_api_bp = Blueprint("notification_api", __name__, url_prefix="/api/notifications")


@notification_api_bp.get("")
@active_user_required
def list_notifications():
    unread_only = request.args.get("unread") == "true"
    query = Notification.query.filter_by(user_id=current_user.id)
    if unread_only:
        query = query.filter_by(is_read=False)
    items = query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(50).all()
    unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return success_response(
        {"items": [n.to_dict() for n in items], "unread_count": unread_count},
        "Notifications loaded.",
    )


@notification_api_bp.put("/<int:notif_id>/read")
@active_user_required
def mark_read(notif_id: int):
    notif = Notification.query.filter_by(id=notif_id, user_id=current_user.id).first()
    if not notif:
        return error_response("Notification not found.", 404)
    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.commit()
    return success_response({"notification": notif.to_dict()}, "Notification marked as read.")


@notification_api_bp.put("/read-all")
@active_user_required
def mark_all_read():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True, "read_at": now}
    )
    db.session.commit()
    return success_response({}, "All notifications marked as read.")


@notification_api_bp.delete("/<int:notif_id>")
@active_user_required
def delete_notification(notif_id: int):
    notif = Notification.query.filter_by(id=notif_id, user_id=current_user.id).first()
    if not notif:
        return error_response("Notification not found.", 404)
    db.session.delete(notif)
    db.session.commit()
    return success_response({}, "Notification deleted.")
