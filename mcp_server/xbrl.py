"""Pure selection rules for SEC XBRL observations. No network access."""
from datetime import date


# First concept is preferred. The alternatives cover issuers and years that tag the
# same line differently. The concept actually used is always returned to the caller.
METRIC_TO_CONCEPTS = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "assets": ("Assets",),
}

INSTANT_METRICS = {"assets"}


def get_duration_days(observation: dict) -> int | None:
    """Days covered by a duration fact. Instant facts return None."""

    start = observation.get("start")
    end = observation.get("end")

    if not start or not end:
        return None

    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def matches_requested_period(
    observation: dict,
    metric: str,
    form: str,
) -> bool:
    """Match annual (10-K) or single-quarter (10-Q) observations, amendments included."""

    if observation.get("form") not in (form, form + "/A"):
        return False

    if metric in INSTANT_METRICS:
        return bool(observation.get("end")) and not observation.get("start")

    days = get_duration_days(observation)

    if days is None:
        return False

    if form == "10-K":
        return observation.get("fp") == "FY" and 300 <= days <= 400

    if form == "10-Q":
        return 60 <= days <= 120

    return False


def period_label(observation: dict, form: str) -> str:
    """Label the period from its own dates, never from the filing's fiscal year."""

    end = observation["end"]

    if not observation.get("start"):
        return f"as of {end}"

    if form == "10-K":
        return f"fiscal year ended {end}"

    return f"three months ended {end}"


def select_observations(
    observations: list[dict],
    metric: str,
    form: str,
    limit: int,
) -> list[dict]:
    """
    Keep the most recently filed value for each distinct period.

    SEC's `fy` and `fp` describe the filing that reported the value, not the period.
    FY2025 revenue repeated in the FY2026 10-K carries fy=2026, so it is returned
    as `filing_fiscal_year` and the period is labelled from start and end dates.
    """

    latest: dict[tuple, dict] = {}

    for observation in observations:
        if not matches_requested_period(observation, metric, form):
            continue

        key = (observation.get("start"), observation["end"])
        kept = latest.get(key)

        if kept is None or observation.get("filed", "") > kept.get("filed", ""):
            latest[key] = observation

    chosen = sorted(latest.values(), key=lambda o: o["end"], reverse=True)[:limit]

    return [
        {
            "value": o.get("val"),
            "period": period_label(o, form),
            "start": o.get("start"),
            "end": o["end"],
            "duration_days": get_duration_days(o),
            "filed": o.get("filed"),
            "form": o.get("form"),
            "filing_fiscal_year": o.get("fy"),
            "filing_fiscal_period": o.get("fp"),
            "accession_number": o.get("accn"),
        }
        for o in chosen
    ]
