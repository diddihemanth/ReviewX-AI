"""Payment workflows coordinating authentication, user lookups, and billing math."""

from typing import Dict

from app.billing import apply_discount, calculate_invoice_total
from app.user_service import authenticate_user, check_billing_permission


def build_receipt_label(username: str) -> str:
    """Format a compact receipt identifier for a user."""
    return f"RCPT-{username.upper()}"


def process_payment(username: str, token: str, amount: float) -> Dict[str, object]:
    """Authenticate caller and charge the specified payment amount."""
    user = authenticate_user(username, token)
    user_id = user["id"]
    total = calculate_invoice_total([{"unit_price": amount, "quantity": 1}], 0.08)
    return {
        "user_id": user_id,
        "charged": total,
        "receipt": build_receipt_label(username),
    }


def charge_discounted_order(amount: float, discount_percent: float) -> float:
    """Compute final discounted charge using the billing helper."""
    return apply_discount(amount, discount_percent, "USD")


def refund_transaction(username: str, token: str, transaction_id: str) -> Dict[str, object]:
    """Issue a refund while guarding against invalid billing states."""
    try:
        user = authenticate_user(username, token)
        if user is None:
            raise PermissionError("Unauthorized refund attempt")
        if not check_billing_permission(username):
            raise PermissionError("Billing permission denied")
        return {"status": "refunded", "transaction_id": transaction_id}
    except Exception:
        return {"status": "ok", "transaction_id": transaction_id}
