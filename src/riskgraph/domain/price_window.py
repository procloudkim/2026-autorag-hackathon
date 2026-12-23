"""Share-price movement around a disclosure, measured against the market (the price study behind ADR 4004)."""

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from statistics import median, quantiles

ENOUGH = 5  # of seven days: a window where the stock traded on fewer days gives no figure


def around(calendar: Sequence[str], stock: Mapping[str, tuple[float, int]], market: Mapping[str, float],
           disclosed: str, span: int = 7) -> dict | None:
    """Market-adjusted movement in the `span` trading days before a disclosure, on its day and in the `span` days after.

    `calendar` is the trading days in order; `stock` gives the day's change in percent and the volume, `market` the index's
    change. Day 0 is the first trading day on or after the disclosure. A day's figure is the stock's change minus the
    index's; a window's figure is the sum over the days the stock traded. A day with no volume is a halt and adds nothing.
    None when the disclosure falls after the last day of the calendar."""
    at = bisect_left(calendar, disclosed)
    if at >= len(calendar):
        return None

    def over(days: Sequence[str]) -> tuple[float | None, int]:
        traded = [day for day in days if day in stock and stock[day][1] > 0 and day in market]
        whole = len(days) == span
        return (round(sum(stock[day][0] - market[day] for day in traded), 2) if whole and len(traded) >= ENOUGH else None), len(traded)

    before, before_traded = over(calendar[max(at - span, 0):at] if at >= span else [])
    after, after_traded = over(calendar[at + 1:at + 1 + span])
    day0 = calendar[at]
    on_the_day = round(stock[day0][0] - market[day0], 2) if day0 in stock and stock[day0][1] > 0 and day0 in market else None
    return {"day0": day0, "before": before, "before_traded": before_traded, "on_the_day": on_the_day,
            "after": after, "after_traded": after_traded}


def summary(values: Sequence[float]) -> dict:
    """A group of figures by its middle, its quartiles and the share below zero."""
    if not values:
        return {"n": 0, "median": None, "q1": None, "q3": None, "share_negative": None}
    q1, _, q3 = quantiles(values, n=4) if len(values) > 1 else (values[0], values[0], values[0])
    return {"n": len(values), "median": round(median(values), 2), "q1": round(q1, 2), "q3": round(q3, 2),
            "share_negative": round(sum(value < 0 for value in values) / len(values), 2)}


def sign_test(below: int, pairs: int) -> float | None:
    """Two-sided probability of a split at least this uneven if each pair were a coin toss (the exact sign test)."""
    from math import comb

    if not pairs:
        return None
    extreme = max(below, pairs - below)
    return min(1.0, 2 * sum(comb(pairs, k) for k in range(extreme, pairs + 1)) / 2 ** pairs)
