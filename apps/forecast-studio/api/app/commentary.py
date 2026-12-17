"""The board commentary on the P&L and the summary of the EBITDA bridge (FORECAST_STUDIO.md section 6.2). Pure code.

From the figures a page shows, this module makes three things at once: the facts (figures already rounded and written as
displayed, with the way each one moved), the text written by code that every visitor sees, and what Claude is given when a visitor
asks it to write the text instead. Claude's text is shown only if app/ai_verify.py accepts it against the same facts.

Every amount is in thousands of euros, so that no sentence mixes styles. Names of a visitor's own scenarios are not passed on.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, ConfigDict

from engine.state import Dimensions

from .ai_verify import _SENTENCE, Fact, Problem, check
from .attention import month_label
from .plview import PlTable
from .scenarios import round_half_up
from .schemas import BridgeOut
from .series import fiscal_year_end_year
from .textfilter import _LINK

MAX_BULLETS, MAX_BULLET_CHARS, MAX_SENTENCE_CHARS = 5, 300, 350
SMALL = 500  # euros: less than this prints as €0K, and counts as no change


@dataclass
class Writing:
    basis: str  # what is compared with what, over which months (written by code, shown above the text)
    lines: list[str] = field(default_factory=list)  # the text written by code
    facts: dict[str, Fact] = field(default_factory=dict)
    sheet: list[str] = field(default_factory=list)  # the facts in words, for the AI
    periods: list[str] = field(default_factory=list)  # labels any sentence may name

    def add(self, fact: Fact, words: str) -> None:
        self.facts[fact.id] = fact
        self.sheet.append(f"{fact.id}: {words}")


def scenario_name(scenario_id: str, name: str) -> str:
    """A visitor can send any name for a scenario of their own; only the names the app gives are used in text."""
    if scenario_id in ("base", "up", "down", "budget", "published") or re.fullmatch(r"AI scenario [1-5]", name):
        return name
    return "Your scenario"


def _k(value: float) -> str:
    return f"€{abs(round_half_up(value / 1000)):,}K"


def _signed_k(value: float) -> str:
    return f"{'−' if value <= -SMALL else ''}{_k(value)}"


def _pct(value: float) -> str:
    return f"{abs(value):.1f}%"


def _way(change: float) -> str:
    return "higher" if change > 0 else "lower"


def _sign(change: float) -> int:
    return 1 if change > 0 else -1


def _periods(months: Sequence[date], names: Sequence[str]) -> list[str]:
    n = len(months)
    out = [*names, f"{n} months", f"next {n} months", "12 months", "next 12 months"]
    out += [month_label(m) for m in months]
    out += [f"FY{fiscal_year_end_year(m) % 100:02d}" for m in months]
    out += [w for name in names for w in re.findall(r"[A-Z][a-z]{2}-\d{2}|FY\d{2}", name)]
    return list(dict.fromkeys(out))


def _span(months: Sequence[date]) -> str:
    first, last = month_label(months[0]), month_label(months[-1])
    return first if first == last else f"{first} – {last}"


# ----------------------------------------------------------------------------- the P&L commentary


def pl_writing(table: PlTable, dims: Dimensions, compare_id: str) -> Writing | None:
    """The scenario of the P&L against what it is compared with, over the months both have (the fiscal year against the Budget holds its
    actual months too, like the table). None: nothing to compare."""
    months = table.compare_months
    if not table.compare_name or not months:
        return None
    rows = {r.id: r for r in table.rows}
    actual = range(len(table.actual_months)) if table.mode == "fy" else range(0)  # the fiscal year counts its actual months

    def totals(codes: Sequence[str]) -> tuple[float, float]:
        now = sum(rows[c].forecast[m] for c in codes for m in months) + sum(rows[c].actual[i] for c in codes for i in actual)
        then = sum(rows[c].compare[m] for c in codes for m in months)  # type: ignore[index, misc]
        then += sum(rows[c].compare_actual[i] for c in codes for i in actual)  # type: ignore[index, misc]
        return now, then

    of = {kind: [a.code for a in dims.accounts if a.kind == kind] for kind in ("rev", "pay", "np")}
    cogs = [a.code for a in dims.accounts if a.kind != "rev" and a.function == "COGS"]
    revenue, pay, non_pay = totals(of["rev"]), totals(of["pay"]), totals(of["np"])
    ebitda = (revenue[0] - pay[0] - non_pay[0], revenue[1] - pay[1] - non_pay[1])
    streams = [totals([code]) for code in dims.revenue_accounts]
    movers = sorted(((totals([c]), dims.account(c).name, c) for c in of["np"]), key=lambda x: -abs(x[0][0] - x[0][1]))[:3]
    if all(abs(now - then) < SMALL for now, then in [*streams, pay, non_pay, *[x[0] for x in movers]]):
        return None

    name = scenario_name(table.scenario_id, table.scenario_name)
    against = scenario_name(compare_id, table.compare_name)
    dates = [*table.actual_months[: len(actual)], *[table.forecast_months[m] for m in months]]
    if table.mode == "fy":  # "Base against Budget FY27, fiscal year FY27: 2 actual + 10 forecast months"
        basis = f"{name} against {against}, {_span(dates)} ({len(dates)} months: {len(actual)} actual + {len(months)} forecast)"
    else:
        basis = f"{name} against {against}, {_span(dates)} ({len(months)} months)"
    out = Writing(basis=basis, periods=_periods(dates, [name, against]))

    def moved(fid: str, subject: str, words: tuple[str, ...], pair: tuple[float, float], *, cost=False, share=False) -> str | None:
        """Adds the fact of one change and returns how the text writes it: "€240K (0.8%) higher". None: no change."""
        now, then = pair
        change = now - then
        if abs(change) < SMALL:
            return None
        values = [_k(change)]
        written = _k(change)
        if share and then:
            values.append(_pct(change / abs(then) * 100))
            written = f"{written} ({values[-1]})"
        fact = Fact(fid, fid, tuple(values), words, change=_sign(change), effect=_sign(-change if cost else change))
        said = f"{subject} is {_way(change)} than {against} by {written}."
        if cost:
            said += " That takes away from EBITDA." if change > 0 else " That adds to EBITDA."
        out.add(fact, said)
        return f"{written} {_way(change)}"

    def level(fid: str, subject: str, value: str) -> str:
        out.add(Fact(fid, fid.removesuffix("_now"), (value.lstrip("−"),)), f"{subject} is {value}.")
        return value

    revenue_now = level("revenue_now", "Revenue", _signed_k(revenue[0]))
    revenue_vs = moved("revenue", "Revenue", ("revenue",), revenue, share=True)
    out.lines.append(f"Revenue is {revenue_now}, {f'{revenue_vs} than' if revenue_vs else 'in line with'} {against}.")

    ebitda_now = level("ebitda_now", "EBITDA", _signed_k(ebitda[0]))
    ebitda_vs = moved("ebitda", "EBITDA", ("ebitda",), ebitda, share=True)
    line = f"EBITDA is {ebitda_now}, {f'{ebitda_vs} than' if ebitda_vs else 'in line with'} {against}"
    margins = [e / r * 100 if r else None for e, r in zip(ebitda, revenue, strict=True)]
    if margins[0] is not None and margins[1] is not None:
        margin = f"{'−' if margins[0] < 0 else ''}{_pct(margins[0])}"
        level("margin_now", "The EBITDA margin", margin)
        points = margins[0] - margins[1]
        if abs(points) >= 0.05:
            written = f"{abs(points):.1f} pp"
            out.add(
                Fact("margin", "margin", (written,), ("ebitda margin", "margin"), change=_sign(points)),
                f"The EBITDA margin is {_way(points)} than {against} by {written}.",
            )
            line += f"; the EBITDA margin is {margin}, {written} {_way(points)}"
    out.lines.append(line + ".")

    gross = [(revenue[i] - totals(cogs)[i]) / revenue[i] * 100 if revenue[i] else None for i in (0, 1)]
    if gross[0] is not None and gross[1] is not None and abs(gross[0] - gross[1]) >= 0.05:
        points = gross[0] - gross[1]
        out.add(
            Fact("gross_margin", "gross_margin", (_pct(gross[0]), f"{abs(points):.1f} pp"), ("gross margin",), change=_sign(points)),
            f"The gross margin is {_pct(gross[0])}, {_way(points)} than {against} by {abs(points):.1f} pp.",
        )

    labels = ("Subscription revenue", "usage and overage revenue", "professional services revenue")
    parts = []
    for fid, label, pair in zip(("subscription", "usage", "services"), labels, streams, strict=True):
        written = moved(fid, label[0].upper() + label[1:], (label.lower().removesuffix(" revenue"),), pair)
        if written:
            parts.append(f"{label} {'is ' if not parts else ''}{written}")
    if parts:
        listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
        out.lines.append(f"{listed[0].upper()}{listed[1:]}.")

    pay_vs = moved("payroll", "Payroll cost", ("payroll",), pay, cost=True)
    np_vs = moved("non_payroll", "Non-payroll cost", ("non-payroll",), non_pay, cost=True)
    costs = [text for text in (pay_vs and f"payroll is {pay_vs}", np_vs and f"non-payroll costs are {np_vs}") if text]
    if costs:
        listed = " and ".join(costs)
        out.lines.append(f"Against {against}, {listed}.")

    largest = []
    for pair, account, code in movers:
        written = moved(f"acc_{code}", account, (account.lower(),), pair, cost=True)
        if written and len(largest) < 2:
            largest.append(f"{account} ({written})")
    if largest:
        out.lines.append(f"The largest non-payroll {'moves are' if len(largest) > 1 else 'move is'} {' and '.join(largest)}.")
    out.lines = out.lines[:MAX_BULLETS]
    return out


# ----------------------------------------------------------------------------- the bridge summary


def bridge_writing(bridge: BridgeOut, months: Sequence[date]) -> Writing | None:
    """The facts of the bridge as drawn. The code's own text is the sentence the page already shows. None: nothing moves."""
    steps = [s for s in bridge.steps if abs(s.amount) >= SMALL]
    if bridge.fromValue is None or bridge.toValue is None or not steps:
        return None
    start, end = scenario_name(bridge.fromId, bridge.fromName), scenario_name(bridge.toId, bridge.toName)
    dates = [months[m] for m in bridge.months]
    out = Writing(basis=f"{start} to {end}, {_span(dates)}", periods=_periods(dates, [start, end]), lines=[bridge.sentence])
    out.add(Fact("from", "ebitda", (_k(bridge.fromValue),)), f"{start} EBITDA is {_signed_k(bridge.fromValue)}.")
    out.add(Fact("to", "ebitda", (_k(bridge.toValue),)), f"{end} EBITDA is {_signed_k(bridge.toValue)}.")
    change = bridge.toValue - bridge.fromValue
    if abs(change) >= SMALL:
        values = [_k(change)]
        if bridge.fromValue:
            values.append(_pct(change / abs(bridge.fromValue) * 100))
        out.add(
            Fact("change", "ebitda", tuple(values), ("ebitda",), change=_sign(change)),
            f"{end} EBITDA is {_way(change)} than {start} by {' or '.join(values)}.",
        )
    for step in sorted(steps, key=lambda s: -abs(s.amount)):
        revenue = step.id.startswith("rev-")
        label = f"{step.label} revenue" if revenue else step.label if step.id == "payroll" else f"{step.label} costs"
        moved = _sign(step.amount) if revenue else -_sign(step.amount)  # a cost that adds to EBITDA went down
        fid = step.id.replace("-", "_").replace("&", "n")
        words = (step.label.lower(),)
        does = "adds" if step.amount > 0 else "takes away"
        out.add(
            Fact(fid, fid, (_k(step.amount),), words, change=moved, effect=_sign(step.amount)),
            f"{label}: {_way(moved)} by {_k(step.amount)}, which {does} {_k(step.amount)} of EBITDA.",
        )
    return out


# ----------------------------------------------------------------------------- asking Claude


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Bullet(_Strict):
    text: str
    facts: list[str]


class Commentary(_Strict):
    bullets: list[Bullet]


class Summary(_Strict):
    sentence: str
    facts: list[str]


_RULES = """Rules, all of them strict; a text that breaks one is thrown away:
- Use only the figures of the facts, copied character for character (€240K stays €240K). Never add, subtract, round or compute one.
- List, for every piece of text, the ids of all the facts whose figures or directions it uses.
- Say direction in words (higher, lower, adds, takes away), never with a plus or minus sign. A higher cost takes away from EBITDA.
- Do not write "not", "no" or "without" in a part that speaks of a change.
- Do not write any number in words, and do not name a month or period that is not in the facts.
- Give no explanation the facts do not contain: nothing about markets, customers, demand, decisions or the future.
- Plain business English, no headings, no links."""

SYSTEM_COMMENTARY = f"""You write the board commentary on the forecast of a made-up software company, from facts the application
computed. Write 3 to 5 bullet points, each one or two short sentences: first revenue and EBITDA against the comparison, then what
drives the difference, the largest first.

{_RULES}"""

SYSTEM_BRIDGE = f"""You sum up an EBITDA bridge of a made-up software company in one sentence, from facts the application computed:
how EBITDA differs between the two versions, and the two or three steps that explain most of it.

Write exactly one sentence of at most 45 words.

{_RULES}"""


def user_message(writing: Writing) -> str:
    return f"Compared: {writing.basis}.\n\nFacts:\n" + "\n".join(writing.sheet)


def _plain_problems(text: str, limit: int) -> list[Problem]:
    if not text.strip():
        return [Problem("shape", "Do not return an empty text.")]
    if len(text) > limit:
        return [Problem("too_long", f"Keep it under {limit} characters.")]
    if _LINK.search(text):
        return [Problem("link", "Write no links or addresses.")]
    return []


def check_commentary(answer: Commentary, writing: Writing) -> list[Problem]:
    if not 1 <= len(answer.bullets) <= MAX_BULLETS:
        return [Problem("shape", f"Write 3 to {MAX_BULLETS} bullet points.")]
    problems = [p for b in answer.bullets for p in _plain_problems(b.text, MAX_BULLET_CHARS)]
    return problems + check([(b.text, b.facts) for b in answer.bullets], writing.facts, writing.periods)


def check_summary(answer: Summary, writing: Writing) -> list[Problem]:
    problems = _plain_problems(answer.sentence, MAX_SENTENCE_CHARS)
    if len(_SENTENCE.split(answer.sentence.strip())) > 1:
        problems.append(Problem("shape", "Write exactly one sentence."))
    return problems + check([(answer.sentence, answer.facts)], writing.facts, writing.periods)
