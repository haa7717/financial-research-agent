def calculate_growth(
    current: float,
    previous: float,
) -> dict:
    """
    Calculate absolute and percentage change between two values.
    """

    if previous == 0:
        raise ValueError(
            "Previous value cannot be zero when calculating growth."
        )

    absolute_change = current - previous

    percent_change = (
        absolute_change / previous
    ) * 100

    return {
        "current": current,
        "previous": previous,
        "absolute_change": round(
            absolute_change,
            4,
        ),
        "percent_change": round(
            percent_change,
            4,
        ),
    }


def calculate_operating_margin(
    operating_income: float,
    revenue: float,
) -> dict:
    """
    Calculate operating margin as a percentage of revenue.
    """

    if revenue == 0:
        raise ValueError(
            "Revenue cannot be zero when calculating operating margin."
        )

    margin_percent = (
        operating_income / revenue
    ) * 100

    return {
        "operating_income": operating_income,
        "revenue": revenue,
        "operating_margin_percent": round(
            margin_percent,
            4,
        ),
    }