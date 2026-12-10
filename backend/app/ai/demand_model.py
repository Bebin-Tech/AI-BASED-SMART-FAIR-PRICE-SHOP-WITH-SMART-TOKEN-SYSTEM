from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error

MINIMUM_MONTHS = 3
MINIMUM_TREND_MONTHS = 6
QUANTITY_SCALE = Decimal("0.001")


@dataclass(frozen=True)
class DemandProjection:
    method: str
    monthly_demand: Decimal
    next_month_demand: Decimal
    months_used: int
    validation_months: int
    mae: Decimal | None
    baseline_mae: Decimal | None


def quantity(value: float) -> Decimal:
    return Decimal(str(max(0.0, value))).quantize(QUANTITY_SCALE)


def predict_trend(values: np.ndarray, ahead: int = 1) -> float:
    periods = np.arange(len(values), dtype=float).reshape(-1, 1)
    model = Ridge(alpha=1.0).fit(periods, values)
    return max(0.0, float(model.predict([[len(values) + ahead - 1]])[0]))


@lru_cache(maxsize=2048)
def forecast(values: tuple[Decimal, ...]) -> DemandProjection | None:
    if len(values) < MINIMUM_MONTHS:
        return None
    series = np.array(values, dtype=float)
    baseline = float(np.mean(series[-MINIMUM_MONTHS:]))
    if len(values) < MINIMUM_TREND_MONTHS:
        return DemandProjection("recent_average", quantity(baseline), quantity(baseline), len(values), 0, None, None)

    validation = series[MINIMUM_MONTHS:]
    predicted_trend = [predict_trend(series[:end]) for end in range(MINIMUM_MONTHS, len(series))]
    predicted_baseline = [np.mean(series[end - MINIMUM_MONTHS:end]) for end in range(MINIMUM_MONTHS, len(series))]
    trend_mae = float(mean_absolute_error(validation, predicted_trend))
    baseline_mae = float(mean_absolute_error(validation, predicted_baseline))
    trend_selected = trend_mae < baseline_mae
    return DemandProjection(
        "ridge_trend" if trend_selected else "recent_average",
        quantity(predict_trend(series)) if trend_selected else quantity(baseline),
        quantity(predict_trend(series, 2)) if trend_selected else quantity(baseline),
        len(values), len(validation), quantity(min(trend_mae, baseline_mae)), quantity(baseline_mae),
    )
