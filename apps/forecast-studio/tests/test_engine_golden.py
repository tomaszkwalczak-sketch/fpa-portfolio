"""FS-01, the golden test: the Python engine must match the mockup's JavaScript engine within EUR 1 for every P&L line,
ARR bridge line, headcount line and cash line in every month, on the fixed inputs of golden/fixture_engine.json.

The fixture is made by golden/make_fixture.mjs, which runs the mockup's own code in Node. This test needs no database.

One difference from the mockup is on purpose (milestone 4.10j, engine 1.1.0): the mockup applies the January price increase to all of
the opening ARR, the engine to the share that renews in January (core.JANUARY_RENEWAL_SHARE). The comparison with the mockup therefore
runs with that share set to 1, which keeps every other line checked against the mockup; the next test pins the difference itself.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from engine import core
from engine.core import apply_adjustments, run_cash, run_operations
from engine.drivers import Adjustment, Drivers
from engine.state import (
    Account,
    CovenantSettings,
    Department,
    Dimensions,
    EngineSettings,
    HistoryState,
)

FIXTURE = json.loads((Path(__file__).parent / "golden" / "fixture_engine.json").read_text(encoding="utf-8"))
TOLERANCE = 1.0  # EUR


def month_ends(first_year: int, first_month: int) -> tuple[date, ...]:
    out = []
    y, m = first_year, first_month
    for _ in range(12):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        out.append(date.fromordinal(nxt.toordinal() - 1))
        y, m = nxt.year, nxt.month
    return tuple(out)


def fixture_history() -> tuple[HistoryState, EngineSettings]:
    f = FIXTURE
    roles = {"ps": "ps", "rd": "rd"}
    dims = Dimensions(
        regions=tuple(f["regions"]),
        products=tuple(f["products"]),
        departments=tuple(
            Department(d["key"], d["name"], d["function"], d["payrollAccount"], roles.get(d["key"])) for d in f["departments"]
        ),
        accounts=tuple(Account(a["code"], a["name"], a["kind"], a["function"]) for a in f["accounts"]),
        na_region=1,  # the mockup applies the dollar to its second region (North America)
    )
    h = f["history"]
    history = HistoryState(
        as_of=date(2026, 9, 30),
        months=month_ends(2026, 10),  # October 2026 to September 2027: the mockup's window, January at index 3
        dims=dims,
        arr=h["arr"],
        hc=h["hc"],
        cash=h["cash"],
        deferred=h["deferred"],
        bills=h["bills"],
        costs=h["costs"],
        ebitda_history=[0.0] * 12,
        fx_ref=f["settings"]["fxRef"],
    )
    st = f["settings"]
    settings = EngineSettings(
        upf=st["upf"],
        def_idx=st["defIdx"],
        collect=tuple(st["collect"]),
        pay=tuple(st["pay"]),
        tax_pct=st["tax"],
        interest_pct=st["interest"],
        covenants=CovenantSettings({}, None, 0.0, 3.0),
    )
    return history, settings


def assert_close(name: str, got: list[float], want: list[float]) -> None:
    assert len(got) == len(want) == 12, name
    for m, (g, w) in enumerate(zip(got, want, strict=True)):
        assert abs(g - w) <= TOLERANCE, f"{name} month {m}: python {g:,.2f} vs mockup {w:,.2f}"


@pytest.fixture
def mockup_price_increase(monkeypatch):
    """The mockup's way: the increase on all of the ARR in January."""
    monkeypatch.setattr(core, "JANUARY_RENEWAL_SHARE", 1.0)


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=[c["name"] for c in FIXTURE["cases"]])
def test_python_engine_matches_the_mockup_engine(case, mockup_price_increase):
    history, settings = fixture_history()
    drivers = Drivers.model_validate(case["drivers"])
    adjustments = [Adjustment.model_validate(a) for a in case["adjustments"]]
    want = case["expected"]

    op = run_operations(history, drivers)
    pl, cells = apply_adjustments(op.pl, adjustments)
    cash = run_cash(history, pl, op, settings)

    for code, values in want["plBefore"].items():
        assert_close(f"P&L before adjustments {code}", op.pl[code], values)
    for code, values in want["pl"].items():
        assert_close(f"P&L {code}", pl[code], values)
    for key, values in want["arr"].items():
        assert_close(f"ARR {key}", op.bridge[key], values)
    for r, bridge in enumerate(want["arrByRegion"]):
        for key, values in bridge.items():
            assert_close(f"ARR region {r} {key}", op.bridge_by_region[r][key], values)
    for i, dept in enumerate(want["hc"]):
        got = op.dept[i]
        for key, values in dept.items():
            assert_close(f"headcount dept {i} {key}", getattr(got, key), values)
    assert_close("headcount total", op.hc_total, want["hcTot"])
    assert_close("headcount average", op.hc_avg, want["hcAvg"])
    assert_close("hires total", op.hires_total, want["hiresTot"])
    for j, values in enumerate(want["subProd"]):
        assert_close(f"subscription by product {j}", op.sub_by_product[j], values)
    for key, values in want["capex"].items():
        assert_close(f"capex {key}", op.capex[key], values)
    for key, values in want["fx"].items():
        assert_close(f"fx {key}", op.fx[key], values)

    names = {"int": "interest", "rcS": "rc_s", "rcU": "rc_u", "rcP": "rc_p", "supT": "sup_t"}
    for key, values in want["cash"].items():
        if key == "sup":
            for fn, series in values.items():
                assert_close(f"cash suppliers {fn}", cash.sup[fn], series)
        else:
            assert_close(f"cash {key}", getattr(cash, names.get(key, key)), values)

    # the cell detail: every (account, month) the mockup touched lists the same adjustments with the same effect
    got_cells = {f"{code}|{m}": [(i, d) for i, d in entries] for (code, m), entries in cells.cells.items()}
    assert got_cells.keys() == want["adjCells"].keys()
    for key, entries in want["adjCells"].items():
        assert [e[0] for e in got_cells[key]] == [e[0] for e in entries]
        for (_, g), (_, w) in zip(got_cells[key], entries, strict=True):
            assert abs(g - w) <= TOLERANCE, key


def test_the_fixture_is_not_trivial():
    """A fixture full of zeros would pass anything: check it holds real revenue, cost, cash movement and adjustments."""
    first = FIXTURE["cases"][0]["expected"]
    assert sum(first["pl"]["4010"]) > 20e6
    assert any(abs(v) > 0 for v in first["cash"]["tax"])
    with_adj = FIXTURE["cases"][-1]["expected"]
    assert len(with_adj["adjCells"]) >= 10
    assert len(FIXTURE["cases"]) >= 8


def test_the_price_increase_reaches_the_january_renewals_only():
    """4.10j: the January price increase is the driver's % on one twelfth of the opening ARR, so a twelfth of what the mockup applies."""
    history, _ = fixture_history()
    case = FIXTURE["cases"][0]
    drivers = Drivers.model_validate(case["drivers"])
    assert core.JANUARY_RENEWAL_SHARE == 1 / 12 and drivers.uplift > 0
    jan = history.jan_index
    assert jan is not None
    up = run_operations(history, drivers).bridge["up"]
    assert all(v == 0 for m, v in enumerate(up) if m != jan)
    assert abs(up[jan] - case["expected"]["arr"]["up"][jan] / 12) <= TOLERANCE
    assert up[jan] > 0
