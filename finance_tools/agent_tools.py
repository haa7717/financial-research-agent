import json

from agents import function_tool

from finance_tools.calculations import (
    calculate_growth as _calculate_growth,
    calculate_operating_margin as _calculate_operating_margin,
)


@function_tool
def calculate_growth(
    current: float,
    previous: float,
) -> str:
    """
    Calculate the absolute and percentage growth between two financial values.

    Args:
        current: The current-period value.
        previous: The previous-period value.
    """

    print(
        f"[TOOL] calculate_growth called: "
        f"current={current}, previous={previous}"
    )

    result = _calculate_growth(
        current=current,
        previous=previous,
    )

    return json.dumps(
        result,
        indent=2,
    )


@function_tool
def calculate_operating_margin(
    operating_income: float,
    revenue: float,
) -> str:
    """
    Calculate operating margin from operating income and revenue.

    Args:
        operating_income: Operating income for the period.
        revenue: Revenue for the same period.
    """

    print(
        f"[TOOL] calculate_operating_margin called: "
        f"operating_income={operating_income}, "
        f"revenue={revenue}"
    )

    result = _calculate_operating_margin(
        operating_income=operating_income,
        revenue=revenue,
    )

    return json.dumps(
        result,
        indent=2,
    )