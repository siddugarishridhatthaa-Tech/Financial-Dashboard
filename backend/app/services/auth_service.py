import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from flask import request
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import AuditLog, PasswordResetToken, Role, User, UserSetting
from app.utils.validators import (
    ALLOWED_ACCOUNT_TYPES,
    sanitize_text,
    validate_and_normalize_email,
    validate_password_strength,
)

ph = PasswordHasher()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    if not stored_hash or not password:
        return False
    if stored_hash.startswith("$argon2"):
        try:
            return ph.verify(stored_hash, password)
        except VerifyMismatchError:
            return False
        except Exception:
            return False
    return check_password_hash(stored_hash, password)


def ensure_default_roles() -> dict[str, Role]:
    roles = {}
    for name, desc in [
        ("user", "Standard user role"),
        ("admin", "Administrator role"),
    ]:
        role = Role.query.filter_by(name=name).first()
        if not role:
            role = Role(name=name, description=desc)
            db.session.add(role)
            db.session.flush()
        roles[name] = role
    return roles


def log_audit_event(
    action: str,
    actor_user_id: int | None = None,
    target_user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    metadata: dict | None = None,
    status: str = "success",
) -> None:
    ip_addr = None
    ua = None
    try:
        forwarded = request.headers.get("X-Forwarded-For", "")
        first_ip = forwarded.split(",")[0].strip()
        ip_addr = first_ip or request.remote_addr
        ua = (request.user_agent.string or "")[:255] if request.user_agent else None
    except RuntimeError:
        pass

    entry = AuditLog(
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_addr[:64] if ip_addr else None,
        user_agent=ua,
        metadata_json=metadata or {},
        status=status,
    )
    db.session.add(entry)


def register_user(
    full_name: str,
    email: str,
    password: str,
    account_type: str = "personal",
    phone: str | None = None,
    role_name: str = "user",
) -> User:
    clean_name = sanitize_text(full_name, max_length=120, required=True, field_name="full_name")
    clean_email = validate_and_normalize_email(email)
    validate_password_strength(password)
    clean_account_type = (account_type or "personal").strip().lower()
    if clean_account_type not in ALLOWED_ACCOUNT_TYPES:
        raise ValueError("Invalid account_type selected.")
    clean_phone = sanitize_text(phone, max_length=30, required=False, field_name="phone") or None

    existing = User.query.filter(db.func.lower(User.email) == clean_email).first()
    if existing:
        raise ValueError("An account with this email already exists.")

    roles = ensure_default_roles()
    role = roles.get(role_name) or roles["user"]

    user = User(
        role_id=role.id,
        full_name=clean_name,
        email=clean_email,
        password_hash=hash_password(password),
        account_type=clean_account_type,
        phone=clean_phone,
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()

    settings = UserSetting(user_id=user.id)
    db.session.add(settings)
    log_audit_event("user.register", actor_user_id=user.id, target_user_id=user.id, entity_type="user", entity_id=user.id)
    db.session.commit()
    return user


def authenticate_user(email: str, password: str) -> User:
    clean_email = validate_and_normalize_email(email)
    user = User.query.filter(db.func.lower(User.email) == clean_email).first()
    if not user or not verify_password(user.password_hash, password):
        log_audit_event(
            "user.login_failed",
            target_user_id=user.id if user else None,
            metadata={"email": clean_email},
            status="failed",
        )
        db.session.commit()
        raise ValueError("Invalid email or password.")
    if not user.is_active:
        log_audit_event("user.login_blocked_inactive", actor_user_id=user.id, target_user_id=user.id, status="failed")
        db.session.commit()
        raise PermissionError("Your account has been deactivated. Please contact an administrator.")

    user.last_login_at = utcnow()
    log_audit_event("user.login", actor_user_id=user.id, target_user_id=user.id, entity_type="user", entity_id=user.id)
    db.session.commit()
    return user


def create_password_reset_token(email: str) -> tuple[User | None, str | None]:
    clean_email = validate_and_normalize_email(email)
    user = User.query.filter(db.func.lower(User.email) == clean_email).first()
    if not user or not user.is_active:
        return None, None

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = utcnow() + timedelta(minutes=30)

    # Invalidate previous unused tokens for this user
    PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).update({"used_at": utcnow()})

    record = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    db.session.add(record)
    log_audit_event("user.password_reset_requested", actor_user_id=user.id, target_user_id=user.id)
    db.session.commit()
    return user, raw_token


def reset_password_with_token(raw_token: str, new_password: str) -> User:
    if not raw_token or not isinstance(raw_token, str):
        raise ValueError("Reset token is required.")
    validate_password_strength(new_password)

    token_hash = hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()
    record = PasswordResetToken.query.filter_by(token_hash=token_hash).first()
    if not record or record.used_at is not None or record.expires_at < utcnow():
        raise ValueError("Reset token is invalid or has expired.")

    user = db.session.get(User, record.user_id)
    if not user or not user.is_active:
        raise ValueError("Unable to reset password for this account.")

    user.password_hash = hash_password(new_password)
    record.used_at = utcnow()
    log_audit_event("user.password_reset_completed", actor_user_id=user.id, target_user_id=user.id)
    db.session.commit()
    return user


def change_user_password(user: User, current_password: str, new_password: str) -> None:
    if not verify_password(user.password_hash, current_password):
        raise ValueError("Current password is incorrect.")
    validate_password_strength(new_password)
    if current_password == new_password:
        raise ValueError("New password must differ from current password.")
    user.password_hash = hash_password(new_password)
    log_audit_event("user.password_changed", actor_user_id=user.id, target_user_id=user.id)
    db.session.commit()
