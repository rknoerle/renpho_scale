"""Multi-user matching for Renpho scale measurements."""

from __future__ import annotations

from typing import Any

from .const import (
    ATTR_UNASSIGNED,
    CONF_USER_ATHLETE,
    CONF_USER_MAX_WEIGHT,
    CONF_USER_MIN_WEIGHT,
    CONF_USER_NAME,
    DEFAULT_TOLERANCE_KG,
)

# stores the last assigned weight per user name for nearest-match logic
_last_weights: dict[str, float] = {}


def match_user(
    weight_kg: float,
    users: list[dict[str, Any]],
    tolerance_kg: float = DEFAULT_TOLERANCE_KG,
) -> str | None:
    """Assign a measurement to a configured user.

    Strategy:
    1. Keep users whose configured weight range contains the measurement.
    2. If exactly one remains -> assign it.
    3. If several remain -> assign the one closest to its last known weight.
    4. If none remain -> retry with the tolerance extended around the
       nearest range; otherwise return None (unassigned).
    """
    if not users:
        return None

    in_range = []
    for user in users:
        lo = float(user.get(CONF_USER_MIN_WEIGHT) or 0)
        hi = float(user.get(CONF_USER_MAX_WEIGHT) or 300)
        if lo <= weight_kg <= hi:
            in_range.append(user)

    if len(in_range) == 1:
        return in_range[0][CONF_USER_NAME]
    if len(in_range) > 1:
        # nearest to last known weight wins
        def distance(user: dict[str, Any]) -> float:
            last = _last_weights.get(user[CONF_USER_NAME])
            if last is None:
                # no history: prefer the user whose range center is closest
                lo = float(user.get(CONF_USER_MIN_WEIGHT) or 0)
                hi = float(user.get(CONF_USER_MAX_WEIGHT) or 300)
                return abs(weight_kg - (lo + hi) / 2)
            return abs(weight_kg - last)
        return min(in_range, key=distance)[CONF_USER_NAME]

    # nobody in range: allow tolerance around nearest range
    def edge_distance(user: dict[str, Any]) -> float:
        lo = float(user.get(CONF_USER_MIN_WEIGHT) or 0)
        hi = float(user.get(CONF_USER_MAX_WEIGHT) or 300)
        if weight_kg < lo:
            return lo - weight_kg
        return weight_kg - hi

    nearest = min(users, key=edge_distance)
    if edge_distance(nearest) <= tolerance_kg:
        return nearest[CONF_USER_NAME]
    return ATTR_UNASSIGNED


def remember_weight(user_name: str, weight_kg: float) -> None:
    """Store the last weight of a user for future nearest-matching."""
    _last_weights[user_name] = weight_kg


def get_last_weight(user_name: str) -> float | None:
    return _last_weights.get(user_name)
