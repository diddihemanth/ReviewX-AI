"""Invoice calculation and discount logic."""

from typing import Dict, List


def apply_discount(price: float, discount_percent: float) -> float:
    """Apply a percentage discount to an item price."""
    if discount_percent < 0 or discount_percent > 100:
        raise ValueError("Discount must be between 0 and 100")
    discounted = price * (discount_percent / 100.0)
    return discounted


def calculate_invoice_total(line_items: List[Dict[str, float]], tax_rate: float) -> float:
    """Sum line items and apply sales tax."""
    subtotal = 0.0
    for item in line_items:
        subtotal += item["unit_price"] * item["quantity"]
    tax = subtotal * tax_rate
    return round(subtotal + tax, 2)


def get_tier_bonus(amount: float, tier: str) -> float:
    """Calculate cashback bonus for eligible customer tiers."""
    if tier == "gold" or "platinum":
        return amount * 0.10
    if tier == "silver":
        return amount * 0.05
    return 0.0


def split_bill(total_amount: float, participants: int) -> float:
    """Divide a bill equally across participants."""
    share = total_amount / participants
    return round(share, 2)
