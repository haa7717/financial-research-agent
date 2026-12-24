from mcp_server.xbrl import (
    get_duration_days,
    matches_requested_period,
    select_observations,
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


def _fact(**kw):
    base = {"form": "10-K", "fp": "FY", "start": "2024-07-01", "end": "2025-06-30",
            "val": 100, "fy": 2025, "filed": "2025-07-30", "accn": "A"}
    return base | kw


def test_comparative_figure_is_labelled_by_its_own_period():
    """FY2025 revenue repeated in the FY2026 10-K carries fy=2026."""
    picked = select_observations(
        [_fact(), _fact(fy=2026, filed="2026-07-29", accn="B")],
        "revenue", "10-K", 4,
    )

    assert len(picked) == 1
    assert picked[0]["period"] == "fiscal year ended 2025-06-30"
    assert picked[0]["filing_fiscal_year"] == 2026
    assert picked[0]["accession_number"] == "B"


def test_amended_filing_replaces_original():
    picked = select_observations(
        [_fact(), _fact(form="10-K/A", val=90, filed="2025-09-01")],
        "revenue", "10-K", 4,
    )

    assert [o["value"] for o in picked] == [90]


def test_quarter_and_ytd_with_same_end_are_not_merged():
    quarter = _fact(form="10-Q", fp="Q2", start="2025-10-01", end="2025-12-31", val=81)
    ytd = _fact(form="10-Q", fp="Q2", start="2025-07-01", end="2025-12-31", val=159)

    picked = select_observations([ytd, quarter], "revenue", "10-Q", 4)

    assert [o["value"] for o in picked] == [81]
