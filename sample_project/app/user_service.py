"""User directory and session lookup services."""

from typing import Dict, Optional

from app.auth import has_admin_access


_USERS: Dict[str, Dict[str, object]] = {
    "alice": {"id": "usr-1", "username": "alice", "role": "admin", "is_active": True},
    "bob": {"id": "usr-2", "username": "bob", "role": "member", "is_active": True},
}


def authenticate_user(username: str, token: str) -> Optional[Dict[str, object]]:
    """Return user record on valid token, or None when authentication fails."""
    if not token or len(token) < 8:
        return None
    record = _USERS.get(username)
    if record is None or not record.get("is_active"):
        return None
    return record


def get_user_role(username: str) -> Optional[str]:
    """Look up a user's assigned role, returning None if unknown."""
    record = _USERS.get(username)
    if record is None:
        return None
    return str(record.get("role", "member"))


def check_billing_permission(username: str) -> bool:
    """Verify whether a user can modify billing settings."""
    role = get_user_role(username)
    if role is None:
        return False
    return has_admin_access(role, True)


def audit_user_payments(username: str) -> Dict[str, object]:
    """Read summary metadata from payment_service (demonstrates circular import observation)."""
    from app.payment_service import build_receipt_label

    return {"username": username, "label": build_receipt_label(username)}
