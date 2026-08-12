from mcp_server.server import (
    get_duration_days,
    matches_requested_period,
)


def test_annual_fact_matches_10k():

    observation = {
        "form": "10-K",
        "fp": "FY",
        "start": "2025-07-01",
        "end": "2026-06-30",
    }

    assert (
        get_duration_days(
            observation
        )
        == 364
    )

    assert matches_requested_period(
        observation=observation,
        metric="revenue",
        form="10-K",
    )


def test_quarter_fact_matches_10q():

    observation = {
        "form": "10-Q",
        "fp": "Q1",
        "start": "2025-07-01",
        "end": "2025-09-30",
    }

    assert matches_requested_period(
        observation=observation,
        metric="revenue",
        form="10-Q",
    )


def test_ytd_fact_does_not_match_single_quarter():

    observation = {
        "form": "10-Q",
        "fp": "Q2",
        "start": "2025-07-01",
        "end": "2025-12-31",
    }

    assert not matches_requested_period(
        observation=observation,
        metric="revenue",
        form="10-Q",
    )


def test_assets_are_instant_fact():

    observation = {
        "form": "10-K",
        "fp": "FY",
        "end": "2026-06-30",
    }

    assert matches_requested_period(
        observation=observation,
        metric="assets",
        form="10-K",
    )