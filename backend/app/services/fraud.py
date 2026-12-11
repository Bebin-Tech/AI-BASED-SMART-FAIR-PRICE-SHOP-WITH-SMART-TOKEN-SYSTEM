"""Explainable outliers calibrated on recorded transactions."""
from statistics import median


def unusual_amount(value, history):
    if len(history) < 10:
        return None
    center = median(history)
    deviation = median(abs(amount - center) for amount in history)
    if abs(value - center) > max(6 * deviation, abs(center) / 2, 1):
        return {"amount": str(value), "median": str(center), "samples": len(history)}
    return None
