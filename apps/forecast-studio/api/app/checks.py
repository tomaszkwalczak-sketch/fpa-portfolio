"""The checks of the Publish page (FORECAST_STUDIO.md section 5.8). Pure: the draft and its results in, rows out.

A row passes, warns or fails. A failing row stops the publish until the forecast is changed (or, for a driver, commented). A warning
stops it until the visitor has written why it is acceptable: the same acknowledgement the Home page stores, matched by the note's
id. Covenant breaches are red on Home and cannot be dismissed there; here they too need a comment.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.calculate import ScenarioResult
from engine.state import HistoryState, N

from . import adjustments as adjustment_rules
from .attention import AttentionItem, month_label
from .schemas import AckIn

TOLERANCE_EUR = 1.0


@dataclass(frozen=True)
class Check:
    id: str
    status: str  # pass | warning | fail
    text: str
    target: dict[str, str | int] | None = None  # where "Review" goes
    noteId: str | None = None  # set when a comment settles the row
    comment: str | None = None  # the visitor's comment on it

    @property
    def blocks(self) -> bool:
        return self.status == "fail" or (self.status == "warning" and not self.comment)


def balance_problem(history: HistoryState, result: ScenarioResult) -> str | None:
    """The first month in which the ARR bridge does not close or the cash does not roll forward."""
    bridge, cash = result.operating.bridge, result.cash
    for m in range(N):
        flows = bridge["nb"][m] + bridge["exp"][m] + bridge["up"][m] - bridge["con"][m] - bridge["churn"][m]
        opening = bridge["open"][m]
        if abs(opening + flows - bridge["close"][m]) > TOLERANCE_EUR:
            return f"The ARR bridge does not balance in {month_label(history.months[m])}."
        gap = abs(cash.open[m] + cash.net[m] - cash.close[m])
        if m:
            gap = max(gap, abs(cash.open[m] - cash.close[m - 1]))
        if gap > TOLERANCE_EUR:
            return f"The cash flow does not roll forward in {month_label(history.months[m])}."
    return None


def build(
    history: HistoryState,
    results: dict[str, ScenarioResult],
    scenario: str,
    items: list[AttentionItem],
    adjustments: list,
    acknowledgements: list[AckIn],
    payload_problem: str | None = None,
) -> list[Check]:
    """`items` are the "Needs attention" notes of the draft for the scenario to publish."""
    comments = {a.noteId: a.comment for a in acknowledgements}
    out: list[Check] = []

    problem = payload_problem or balance_problem(history, results[scenario])
    out.append(
        Check("complete", "fail", problem, {"page": "pl", "scenario": scenario})
        if problem
        else Check("complete", "pass", "All 12 months are filled, the ARR bridge balances and cash rolls forward.")
    )

    names = {a.code: a.name for a in history.dims.accounts}
    negative: dict[tuple[str, str], int] = {}  # the first month per scenario and account
    for n in adjustment_rules.negatives(results, adjustments):
        negative.setdefault((n.scenario, n.account), n.month)
    for (sid, account), month in negative.items():
        text = (
            f"{results[sid].name}: an adjustment takes {names.get(account, account)} below zero in {month_label(history.months[month])}."
        )
        out.append(Check(f"neg-{sid}-{account}", "fail", text, {"page": "adjust", "scenario": sid}))
    if not negative:
        out.append(Check("negative", "pass", "No line goes below zero in any scenario."))

    count = len(adjustments)
    out.append(
        Check(
            "adjustments",
            "pass",
            "There are no adjustments."
            if count == 0
            else f"{'The adjustment has' if count == 1 else f'All {count} adjustments have'} a comment.",
        )
    )

    drivers = [i for i in items if i.id.startswith("drv-")]
    for item in drivers:
        comment = comments.get(item.id)
        out.append(
            Check(
                item.id,
                "pass" if comment else "fail",
                item.text.replace(", with no comment", ""),
                dict(item.target),
                item.id,
                comment,
            )
        )
    if not drivers:
        out.append(Check("drivers", "pass", "Every retention rate moved more than 25% has a comment."))

    notes = [i for i in items if i.severity != "info" and not i.id.startswith("drv-")]
    for item in notes:
        out.append(Check(item.id, "warning", item.text, dict(item.target), item.id, comments.get(item.id)))
    if not notes:
        out.append(Check("notes", "pass", "Nothing else needs attention."))
    return out


def blockers(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.blocks]
