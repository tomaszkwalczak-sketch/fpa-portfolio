"""Derive the new history tables (Capex, WorkingCapital, Pipeline, PipelineDeal, FxRate) from the seed files.

Run by hand after export_legacy.py::

    python seed/derive_new_tables.py

Input : database/seed/legacy/*.csv.gz   (never the database)
Output: database/seed/derived/*.csv.gz + manifest.json

Rules that keep the result stable:
* The as-of month and the random seed are read from the data (SyntheticDataNotice); no month is hard-coded.
* Every random number is drawn from a stream keyed by (seed, series, region/month), so adding a month later
  never changes an earlier one.
* All money is Decimal rounded to cents. Capex, WorkingCapital and Pipeline cover actual months only;
  FxRate covers every month-end in the Date table.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import random
import statistics
import sys
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

import seedlib

CENT = Decimal("0.01")

# Assumptions (documented in docs/DATA_PLATFORM.md, milestone 1.2)
HIRE_EQUIPMENT_EUR = Decimal("1800")  # equipment per net new hire
LUMPY_FACTOR = Decimal("2")  # capex above 2x the typical level is a project
UPFRONT_SHARE = Decimal("0.62")  # share of new + renewing subscription ARR billed annually upfront
COLLECT_1M, COLLECT_2M = Decimal("0.42"), Decimal("0.58")
PAY_1M, PAY_2M = Decimal("0.85"), Decimal("0.15")
WIN_RATE = Decimal("0.22")
CYCLE_MONTHS = 3  # average sales cycle; also how far ahead the named open deals reach
FX_BASE = Decimal("1.08")
STAGES = {  # stage -> base probability
    "Qualify": Decimal("0.10"),
    "Discovery": Decimal("0.25"),
    "Proposal": Decimal("0.50"),
    "Negotiation": Decimal("0.75"),
}
# Chance of each stage, by months until the expected close (1 = next month). Closer deals are further along.
STAGE_MIX = {
    1: [("Qualify", 5), ("Discovery", 20), ("Proposal", 35), ("Negotiation", 40)],
    2: [("Qualify", 15), ("Discovery", 35), ("Proposal", 35), ("Negotiation", 15)],
    3: [("Qualify", 35), ("Discovery", 40), ("Proposal", 20), ("Negotiation", 5)],
}
STAGE_AGE_MONTHS = {"Qualify": 0, "Discovery": 1, "Proposal": 2, "Negotiation": 3}  # months since creation
NAME_START = ["Vel", "Tor", "Mar", "Kes", "Lun", "Dra", "Fen", "Sar", "Bel", "Quo", "Zan", "Hol", "Ner", "Pyr"]
NAME_END = ["ora", "ex", "ira", "anto", "ume", "ivo", "eka", "oro", "alis", "ynt", "ade", "ula"]
NAME_TRADE = ["Logistics", "Foods", "Analytics", "Retail", "Energy", "Health", "Media", "Works", "Partners", "Labs"]
NAME_FORM = {
    "EMEA": ["GmbH", "Ltd", "BV", "AB"],
    "North America": ["Inc", "LLC", "Corp"],
    "APAC": ["Pte Ltd", "Pty Ltd", "KK"],
    "LATAM": ["S.A.", "Ltda", "S.A. de C.V."],
}


def stream(seed: int, *key) -> random.Random:
    """A random stream that depends only on the seed and the key, never on what was drawn before."""
    digest = hashlib.sha256("|".join(str(part) for part in (seed, *key)).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def dec(text: str) -> Decimal:
    return Decimal(text)


def month_of(date_key: int) -> tuple[int, int]:
    return date_key // 10000, date_key // 100 % 100


def load_inputs() -> dict:
    d = seedlib.LEGACY_DIR
    notice = seedlib.read_dicts(d, "SyntheticDataNotice")[0]
    as_of = dt.date.fromisoformat(notice["ActualsThrough"])
    as_of_key = as_of.year * 10000 + as_of.month * 100 + as_of.day
    scenarios = seedlib.read_dicts(d, "Scenario")
    actual = int(next(s["ScenarioKey"] for s in scenarios if s["ScenarioType"] == "Actual"))
    base = int(next(s["ScenarioKey"] for s in scenarios
                    if s["ScenarioType"] == "Forecast" and s["ScenarioCase"] == "Base"))
    month_ends = sorted(int(r["DateKey"]) for r in seedlib.read_dicts(d, "Date") if r["IsMonthEnd"] == "1")
    accounts = {int(a["AccountKey"]): a for a in seedlib.read_dicts(d, "Account")}
    return {
        "seed": int(notice["RandomSeed"]),
        "as_of_key": as_of_key,
        "actual": actual,
        "base": base,
        "month_ends": month_ends,
        "actual_months": [m for m in month_ends if m <= as_of_key],
        "accounts": accounts,
        "regions": {int(r["RegionKey"]): r["Region"] for r in seedlib.read_dicts(d, "Region")},
        "fin": seedlib.read_dicts(d, "Financials"),
        "arr": seedlib.read_dicts(d, "RecurringRevenue"),
        "hc": seedlib.read_dicts(d, "Headcount"),
        "cash": seedlib.read_dicts(d, "CashFlow"),
    }


# ----------------------------------------------------------------------------- Capex
def derive_capex(inp: dict) -> list[list[str]]:
    months = inp["actual_months"]
    capex = {int(r["DateKey"]): dec(r["CapitalExpenditure"]) for r in inp["cash"] if int(r["ScenarioKey"]) == inp["actual"]}
    revenue: dict[int, Decimal] = defaultdict(Decimal)
    for r in inp["fin"]:
        if int(r["ScenarioKey"]) == inp["actual"] and inp["accounts"][int(r["AccountKey"])]["IsRevenue"] == "1":
            revenue[int(r["DateKey"])] += dec(r["Amount"])
    headcount: dict[int, int] = defaultdict(int)
    for r in inp["hc"]:
        if int(r["ScenarioKey"]) == inp["actual"]:
            headcount[int(r["DateKey"])] += int(r["Headcount"])

    typical_rate = statistics.median(capex[m] / revenue[m] for m in months)
    rows = []
    for i, m in enumerate(months):
        hires = max(0, headcount[m] - headcount[months[i - 1]]) if i else 0
        equipment = HIRE_EQUIPMENT_EUR * hires
        typical = money(typical_rate * revenue[m])
        if capex[m] > LUMPY_FACTOR * typical:  # a project: the spike above the typical level
            maintenance = max(Decimal(0), typical - equipment)
            projects = capex[m] - maintenance - equipment
        else:
            maintenance, projects = capex[m] - equipment, Decimal(0)
        assert maintenance >= 0 and projects >= 0, f"negative capex split in {m}"
        for category, amount in (("Maintenance", maintenance), ("New-hire equipment", equipment),
                                 ("Projects", projects)):
            rows.append([str(m), str(inp["actual"]), category, str(amount)])
    return rows


# ------------------------------------------------------------------------ Working capital
def derive_working_capital(inp: dict) -> tuple[list[list[str]], Decimal]:
    months = inp["actual_months"]
    a = inp["actual"]
    revenue: dict[int, Decimal] = defaultdict(Decimal)
    subscription: dict[int, Decimal] = defaultdict(Decimal)
    supplier: dict[int, Decimal] = defaultdict(Decimal)
    for r in inp["fin"]:
        if int(r["ScenarioKey"]) != a:
            continue
        acc, m, amount = inp["accounts"][int(r["AccountKey"])], int(r["DateKey"]), dec(r["Amount"])
        if acc["IsRevenue"] == "1":
            revenue[m] += amount
            if acc["AccountCode"] == "4010":
                subscription[m] += amount
        elif acc["CostType"] == "Non-Payroll":
            supplier[m] += amount
    new_arr: dict[int, Decimal] = defaultdict(Decimal)
    opening_arr: dict[int, Decimal] = defaultdict(Decimal)
    for r in inp["arr"]:
        if int(r["ScenarioKey"]) == a:
            new_arr[int(r["DateKey"])] += dec(r["NewBusinessARR"])
            opening_arr[int(r["DateKey"])] += dec(r["OpeningARR"])
    cf_change = {int(r["DateKey"]): dec(r["ChangeInWorkingCapital"]) for r in inp["cash"] if int(r["ScenarioKey"]) == a}

    # Billings: 62% of new + renewing ARR (renewals spread evenly: opening ARR / 12) billed upfront for the year;
    # the other 38% of subscription and all usage and services are billed in the month they are earned.
    billings = {
        m: money(UPFRONT_SHARE * (new_arr[m] + opening_arr[m] / 12)
                 + (1 - UPFRONT_SHARE) * subscription[m] + (revenue[m] - subscription[m]))
        for m in months
    }
    spend = {m: money(supplier[m]) for m in months}
    first = months[0]

    def lag(series: dict[int, Decimal], i: int, back: int) -> Decimal:
        # Before the first month there is no history: assume the first month repeats (documented assumption).
        return series[months[i - back]] if i - back >= 0 else series[first]

    # Opening balances (end of the month before the first month) from the same rules in steady state.
    ar = money(billings[first] + COLLECT_2M * billings[first])
    dr = money(UPFRONT_SHARE * opening_arr[first] / 2)
    ap = money(spend[first] + PAY_2M * spend[first])
    rows, dso = [], []
    for i, m in enumerate(months):
        paid = money(PAY_1M * lag(spend, i, 1) + PAY_2M * lag(spend, i, 2))
        open_ar, open_dr, open_ap = ar, dr, ap
        dr = open_dr + billings[m] - money(revenue[m])
        ap = open_ap + spend[m] - paid
        # The cash-flow change is reproduced exactly with OtherWorkingCapital = 0: whatever the stated collection
        # pattern (42% after 1 month, 58% after 2) cannot explain is treated as collection timing, so receivables
        # absorb it. change = d_deferred - d_receivables + d_payables must equal the legacy ChangeInWorkingCapital.
        d_ar = (dr - open_dr) + (ap - open_ap) - cf_change[m]
        collected = billings[m] - d_ar
        ar = open_ar + d_ar
        assert ar >= 0, f"receivables would be negative in {m}"
        dso.append((ar / billings[m] * 30, m))
        rows.append([str(m), str(a), str(billings[m]), str(collected), str(ar), str(dr), str(spend[m]), str(paid),
                     str(ap), "0", str(open_ar), str(open_dr), str(open_ap)])
    stats = {"min_dso": min(dso), "max_dso": max(dso), "min_ar": min(Decimal(r[4]) for r in rows)}
    return rows, stats


# ------------------------------------------------------------------------------ Pipeline
def derive_pipeline(inp: dict) -> list[list[str]]:
    months, a, seed = inp["actual_months"], inp["actual"], inp["seed"]
    won: dict[tuple[int, int], Decimal] = defaultdict(Decimal)
    closing: dict[int, Decimal] = defaultdict(Decimal)
    for r in inp["arr"]:
        if int(r["ScenarioKey"]) == a:
            won[(int(r["DateKey"]), int(r["RegionKey"]))] += dec(r["NewBusinessARR"])
            closing[int(r["DateKey"])] += dec(r["ClosingARR"])
    # Monthly growth of the business, used to size the pipeline that resolves CYCLE_MONTHS later.
    growth = (closing[months[-1]] / closing[months[0]]) ** (Decimal(1) / (len(months) - 1)) if len(months) > 1 else Decimal(1)
    rows = []
    for m in months:
        for region in sorted(inp["regions"]):
            rng = stream(seed, "pipeline", region, m)
            win_rate = WIN_RATE * Decimal(rng.randint(920, 1080)) / 1000
            cycle = Decimal(30 + rng.randint(-3, 3)) / 10
            w = won[(m, region)]
            lost = money(w * (1 - win_rate) / win_rate) if w else Decimal(0)
            created = money((w + lost) * growth ** CYCLE_MONTHS)
            rows.append([str(m), str(region), str(created), str(w), str(lost), str(cycle)])
    return rows


def derive_open_deals(inp: dict) -> list[list[str]]:
    seed, base, regions = inp["seed"], inp["base"], inp["regions"]
    as_year, as_month = month_of(inp["as_of_key"])
    first_key = inp["month_ends"][0]
    cells: dict[tuple[int, int], dict[tuple[int, int], Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for r in inp["arr"]:
        if int(r["ScenarioKey"]) == base:
            cell_key = (int(r["ProductKey"]), int(r["SegmentKey"]))
            cells[(int(r["DateKey"]), int(r["RegionKey"]))][cell_key] += dec(r["NewBusinessARR"])
    rows, used_names = [], set()
    for ahead in range(1, CYCLE_MONTHS + 1):
        close_key = seedlib.month_end_key(*seedlib.add_months(as_year, as_month, ahead))
        for region in sorted(regions):
            target = sum(cells[(close_key, region)].values(), Decimal(0))
            if target <= 0:
                continue
            rng = stream(seed, "deals", region, close_key)
            count = max(1, min(8, round(target / 35000) + rng.randint(0, 1)))  # small targets get few deals
            mix = STAGE_MIX[ahead]
            deals = []
            for _ in range(count):
                stage = rng.choices([s for s, _ in mix], weights=[w for _, w in mix])[0]
                prob = STAGES[stage] + Decimal(rng.randint(-4, 4)) / 100
                options = cells[(close_key, region)]
                cell = rng.choices(list(options), weights=[float(v) for v in options.values()])[0]
                deals.append({"stage": stage, "prob": prob, "size": Decimal(rng.randint(50, 200)), "cell": cell,
                              "age": STAGE_AGE_MONTHS[stage] + rng.randint(0, 1)})
            # Scale the sizes so that the probability-weighted ARR is close to the Base forecast (within +-5%).
            goal = target * Decimal(rng.randint(950, 1050)) / 1000
            factor = goal / sum(d["prob"] * d["size"] for d in deals)
            for d in deals:
                arr = max(Decimal(1000), (d["size"] * factor / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100)
                created_y, created_m = seedlib.add_months(as_year, as_month, -d["age"])
                created_key = max(first_key, seedlib.month_end_key(created_y, created_m))
                name = ""
                for _ in range(50):
                    name = (f"{rng.choice(NAME_START)}{rng.choice(NAME_END)} {rng.choice(NAME_TRADE)} "
                            f"{rng.choice(NAME_FORM[regions[region]])}")
                    if name not in used_names:
                        break
                assert name not in used_names, "could not find a unique deal name"
                used_names.add(name)
                rows.append([0, name, str(region), str(d["cell"][0]), str(d["cell"][1]), str(created_key),
                             str(close_key), d["stage"], str(d["prob"]), str(arr)])
    for key, row in enumerate(rows, start=1):  # DealKey in a stable order (close month, region, deal)
        row[0] = str(key)
    return rows


# ------------------------------------------------------------------------------------ FX
# Currency -> (units per 1 EUR around which the rate moves, stream name). EUR itself is 1 and has no row.
# USD keeps its original stream name, so adding GBP never changes a USD rate.
FX_CURRENCIES = {"GBP": (Decimal("0.85"), "fxgbp"), "USD": (FX_BASE, "fx")}


def derive_fx(inp: dict) -> list[list[str]]:
    """EUR/USD and EUR/GBP month-end rates for every month of the Date table: mean-reverting walks."""
    series: dict[str, dict[int, Decimal]] = {}
    for currency, (centre, name) in FX_CURRENCIES.items():
        deviation, rates = Decimal(0), {}
        for m in inp["month_ends"]:
            shock = Decimal(stream(inp["seed"], name, m).randint(-1200, 1200)) / 100000
            deviation = Decimal("0.85") * deviation + shock  # depends only on earlier months and this month's shock
            rates[m] = (centre * deviation.exp()).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        series[currency] = rates
    return [[str(m), currency, str(series[currency][m])] for m in inp["month_ends"] for currency in sorted(FX_CURRENCIES)]


# -------------------------------------------------------------------------------------- main
COLUMNS = {
    "Capex": [("DateKey", "int"), ("ScenarioKey", "int"), ("CapexCategory", "str"), ("Amount", "decimal(18,2)")],
    "WorkingCapital": [("DateKey", "int"), ("ScenarioKey", "int"), ("Billings", "decimal(18,2)"),
                       ("CashCollected", "decimal(18,2)"), ("AccountsReceivable", "decimal(18,2)"),
                       ("DeferredRevenue", "decimal(18,2)"), ("SupplierSpend", "decimal(18,2)"),
                       ("SupplierPayments", "decimal(18,2)"), ("AccountsPayable", "decimal(18,2)"),
                       ("OtherWorkingCapital", "decimal(18,2)"), ("OpeningAccountsReceivable", "decimal(18,2)"),
                       ("OpeningDeferredRevenue", "decimal(18,2)"), ("OpeningAccountsPayable", "decimal(18,2)")],
    "Pipeline": [("DateKey", "int"), ("RegionKey", "int"), ("PipelineCreatedARR", "decimal(18,2)"),
                 ("WonARR", "decimal(18,2)"), ("LostARR", "decimal(18,2)"), ("AvgSalesCycleMonths", "decimal(4,1)")],
    "PipelineDeal": [("DealKey", "int"), ("DealName", "str"), ("RegionKey", "int"), ("ProductKey", "int"),
                     ("SegmentKey", "int"), ("CreatedDateKey", "int"), ("ExpectedCloseDateKey", "int"),
                     ("Stage", "str"), ("Probability", "decimal(5,4)"), ("ARR", "decimal(18,2)")],
    "FxRate": [("DateKey", "int"), ("Currency", "str"), ("RateToEur", "decimal(9,6)")],
}


def format_row(table: str, row: list) -> list[str]:
    """Write every decimal with exactly the scale of its column (0.00, 3.0), so the files look uniform."""
    out = []
    for value, (_, sql_type) in zip(row, COLUMNS[table], strict=True):
        if sql_type.startswith("decimal"):
            scale = int(sql_type.rstrip(")").split(",")[1])
            out.append(f"{Decimal(value):.{scale}f}")
        else:
            out.append(str(value))
    return out


def main() -> int:
    inp = load_inputs()
    working_capital, wc_stats = derive_working_capital(inp)
    tables = {
        "Capex": derive_capex(inp),
        "WorkingCapital": working_capital,
        "Pipeline": derive_pipeline(inp),
        "PipelineDeal": derive_open_deals(inp),
        "FxRate": derive_fx(inp),
    }
    entries = {}
    for table, rows in tables.items():
        rows = [format_row(table, row) for row in rows]
        entries[table] = seedlib.write_table(seedlib.DERIVED_DIR, table, COLUMNS[table], rows)
        print(f"{table:15} {len(rows):>5} rows")
    seedlib.write_manifest(
        seedlib.DERIVED_DIR,
        entries,
        "Derived from database/seed/legacy by seed/derive_new_tables.py (synthetic data). Do not edit by hand.",
    )
    lo, hi = wc_stats["min_dso"], wc_stats["max_dso"]
    print(f"DSO days (AR / billings x 30): min {lo[0]:.1f} in {lo[1]}, max {hi[0]:.1f} in {hi[1]}; "
          f"minimum receivables {wc_stats['min_ar']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
