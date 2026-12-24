def calculate_growth(
    current: float,
    previous: float,
) -> dict:
    """
    Calculate absolute and percentage change between two values.

    A percentage change from a negative base has no usable meaning
    (a swing from -100 to +50 would print as -150%), so it is withheld.
    """

    if previous == 0:
        raise ValueError(
            "Previous value cannot be zero when calculating growth."
        )

    absolute_change = current - previous

    result = {
        "current": current,
        "previous": previous,
        "absolute_change": round(absolute_change, 4),
        "percent_change": None,
    }

    if previous < 0:
        result["note"] = (
            "Percentage change is not meaningful for a negative base."
        )
    else:
        result["percent_change"] = round(
            absolute_change / previous * 100,
            4,
        )

    return result


def calculate_operating_margin(
    operating_income: float,
    revenue: float,
) -> dict:
    """
    Calculate operating margin as a percentage of revenue.
    """

    if revenue <= 0:
        raise ValueError(
            "Revenue must be positive when calculating operating margin."
        )

    return {
        "operating_income": operating_income,
        "revenue": revenue,
        "operating_margin_percent": round(
            operating_income / revenue * 100,
            4,
        ),
    }
