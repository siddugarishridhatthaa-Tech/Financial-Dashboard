import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from email_validator import EmailNotValidError, validate_email

ALLOWED_ACCOUNT_TYPES = {
    "personal",
    "business_owner",
    "shop_owner",
    "student",
    "employee",
    "freelancer",
    "family",
}

ALLOWED_PAYMENT_METHODS = {
    "Cash",
    "UPI",
    "Bank Transfer",
    "Credit Card",
    "Debit Card",
    "Net Banking",
    "Cheque",
    "Auto Debit",
    "Wallet",
    "Other",
}

PASSWORD_REGEX = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,128}$")


def validate_and_normalize_email(raw_email: str) -> str:
    if not raw_email or not isinstance(raw_email, str):
        raise ValueError("Email address is required.")
    info = validate_email(raw_email.strip(), check_deliverability=False)
    return info.normalized.lower()


def validate_password_strength(password: str) -> None:
    if not password or not isinstance(password, str):
        raise ValueError("Password is required.")
    if not PASSWORD_REGEX.match(password):
        raise ValueError(
            "Password must be 8-128 characters and include uppercase, lowercase, and numeric characters."
        )


def parse_decimal_amount(value, field_name: str = "amount", allow_zero: bool = False) -> Decimal:
    if value is None or value == "":
        raise ValueError(f"{field_name} is required.")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid decimal number.")
    if dec.is_nan() or dec.is_infinite():
        raise ValueError(f"{field_name} must be finite.")
    dec = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if allow_zero:
        if dec < Decimal("0.00"):
            raise ValueError(f"{field_name} cannot be negative.")
    else:
        if dec <= Decimal("0.00"):
            raise ValueError(f"{field_name} must be greater than 0.")
    if dec > Decimal("999999999999.99"):
        raise ValueError(f"{field_name} exceeds maximum allowed limit.")
    return dec


def parse_iso_date(value, field_name: str = "date") -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not value or not isinstance(value, str):
        raise ValueError(f"{field_name} is required in YYYY-MM-DD format.")
    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{field_name} must be a valid date in YYYY-MM-DD format.")


def sanitize_text(value: str | None, max_length: int = 255, required: bool = False, field_name: str = "field") -> str:
    cleaned = (value or "").strip() if isinstance(value, str) else ""
    if required and not cleaned:
        raise ValueError(f"{field_name} is required.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters.")
    return cleaned


def parse_pagination(args, default_per_page: int = 20, max_per_page: int = 100) -> tuple[int, int]:
    try:
        page = max(1, int(args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(args.get("per_page", default_per_page))
    except (TypeError, ValueError):
        per_page = default_per_page
    per_page = max(1, min(per_page, max_per_page))
    return page, per_page
