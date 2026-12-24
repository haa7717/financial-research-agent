import pytest

from finance_tools.calculations import (
    calculate_growth,
    calculate_operating_margin,
)


def test_calculate_growth():
    result = calculate_growth(
        current=125,
        previous=100,
    )

    assert result["absolute_change"] == 25

    assert result[
        "percent_change"
    ] == pytest.approx(25.0)


def test_calculate_negative_growth():
    result = calculate_growth(
        current=80,
        previous=100,
    )

    assert result[
        "percent_change"
    ] == pytest.approx(-20.0)


def test_growth_from_zero_raises_error():

    with pytest.raises(ValueError):
        calculate_growth(
            current=100,
            previous=0,
        )


def test_operating_margin():
    result = calculate_operating_margin(
        operating_income=42,
        revenue=210,
    )

    assert result[
        "operating_margin_percent"
    ] == pytest.approx(20.0)


def test_operating_margin_zero_revenue():

    with pytest.raises(ValueError):
        calculate_operating_margin(
            operating_income=10,
            revenue=0,
        )


def test_growth_from_negative_base_is_withheld():
    result = calculate_growth(current=50, previous=-100)

    assert result["absolute_change"] == 150
    assert result["percent_change"] is None
    assert "note" in result
