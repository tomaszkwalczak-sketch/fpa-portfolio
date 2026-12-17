"""A deliberately simple forecast engine that builds publish payloads for the sample versions (milestone 1.3).

It is NOT the Forecast Studio engine (that is Phase 4). It uses a small driver set per region x product and per
account, and only the actual history up to the version's as-of month, so the 3 official sample versions can be
compared with what really happened (rpt.ForecastAccuracy). All amounts are rounded to cents before they are used, so
the payload is internally exact: the ARR bridge closes, cash rolls forward and EBITDA equals the P&L.

Payload schema: docs/FORECAST_STUDIO.md section 4.9.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict

import seedlib

ENGINE_VERSION = "sample-0.1"
TAX_RATE = 0.10  # legacy cash tax rate on positive EBITDA
INTEREST_RATE = 0.024  # legacy interest on opening cash, a year
WC_SHARE_OF_NET_NEW_ARR = 0.15  # legacy working-capital build per EUR of net new ARR
# Cost accounts forecast as a ratio of total revenue, of average headcount, or as a fixed monthly amount.
PCT_OF_REVENUE = ("5010", "5030", "6040")
PER_HEAD_TOTAL = ("6050", "6230", "6240")
PER_HEAD_RD = ("6120",)
FIXED = ("6220",)
COMMISSION = "6020"


def cents(value: float) -> int:
    return int(round(value * 100))


def shift(month_key: int, n: int) -> int:
    year, month = seedlib.add_months(month_key // 10000, month_key // 100 % 100, n)
    return seedlib.month_end_key(year, month)


def iso(month_key: int) -> str:
    return dt.date(month_key // 10000, month_key // 100 % 100, month_key % 100).isoformat()


def load_history(cursor, as_of_key: int) -> dict:
    """Read the actual history up to as_of_key (SELECT only). Nothing after the as-of month is read."""

    def rows(sql, *params):
        cursor.execute(sql, *params)
        return cursor.fetchall()

    actual = rows("SELECT ScenarioKey FROM demo.Scenario WHERE ScenarioType = 'Actual'")[0][0]
    h: dict = {"as_of": as_of_key}
    h["regions"] = {r[0]: r[1] for r in rows("SELECT RegionKey, Region FROM demo.Region")}
    h["products"] = {r[0]: r[1] for r in rows("SELECT ProductKey, Product FROM demo.Product")}
    h["departments"] = {r[0]: r[1] for r in rows("SELECT DepartmentKey, Department FROM demo.Department")}
    h["accounts"] = {
        r[0]: {"key": r[1], "name": r[2], "group": r[3], "type": r[4], "dept": r[5], "rev": bool(r[6])}
        for r in rows(
            "SELECT AccountCode, AccountKey, Account, AccountGroup, CostType, DepartmentKey, IsRevenue "
            "FROM demo.Account ORDER BY AccountKey"
        )
    }
    h["months"] = [
        r[0]
        for r in rows(
            "SELECT DISTINCT DateKey FROM demo.Financials WHERE ScenarioKey = ? AND DateKey <= ? ORDER BY DateKey",
            actual,
            as_of_key,
        )
    ]
    by_key = {v["key"]: code for code, v in h["accounts"].items()}
    fin_account = defaultdict(float)
    fin_cell = defaultdict(float)
    for m, acct, region, product, amount in rows(
        "SELECT DateKey, AccountKey, RegionKey, ProductKey, SUM(Amount) FROM demo.Financials "
        "WHERE ScenarioKey = ? AND DateKey <= ? GROUP BY DateKey, AccountKey, RegionKey, ProductKey",
        actual,
        as_of_key,
    ):
        code = by_key[acct]
        fin_account[(m, code)] += float(amount)
        fin_cell[(m, code, region, product)] += float(amount)
    h["fin_account"], h["fin_cell"] = fin_account, fin_cell
    arr = {}
    for m, r, p, o, n, e, c, ch, cl in rows(
        "SELECT DateKey, RegionKey, ProductKey, SUM(OpeningARR), SUM(NewBusinessARR), SUM(ExpansionARR), SUM(ContractionARR), "
        "SUM(ChurnedARR), SUM(ClosingARR) FROM demo.RecurringRevenue WHERE ScenarioKey = ? AND DateKey <= ? "
        "GROUP BY DateKey, RegionKey, ProductKey",
        actual,
        as_of_key,
    ):
        arr[(m, r, p)] = {
            "open": float(o),
            "new": float(n),
            "exp": float(e),
            "con": float(c),
            "churn": float(ch),
            "close": float(cl),
        }
    h["arr"] = arr
    h["hc"] = {
        (m, d): int(v)
        for m, d, v in rows(
            "SELECT DateKey, DepartmentKey, Headcount FROM demo.Headcount WHERE ScenarioKey = ? AND DateKey <= ?",
            actual,
            as_of_key,
        )
    }
    h["cash"] = {
        r[0]: {"closing": float(r[1]), "ebitda": float(r[2]), "wc": float(r[3]), "capex": float(r[4])}
        for r in rows(
            "SELECT DateKey, ClosingCash, EBITDA, ChangeInWorkingCapital, CapitalExpenditure FROM demo.CashFlow "
            "WHERE ScenarioKey = ? AND DateKey <= ?",
            actual,
            as_of_key,
        )
    }
    return h


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def calculate(h: dict, usage_adjustment: float = 0.0) -> dict:
    """Return the 12-month forecast as cents. usage_adjustment scales usage revenue (a simple 'adjustment')."""
    months = h["months"]
    last12 = months[-12:]
    as_of = h["as_of"]
    future = [shift(as_of, i + 1) for i in range(12)]
    accounts = h["accounts"]
    rev_codes = [c for c, a in accounts.items() if a["rev"]]

    # ---- ARR bridge and revenue per region x product ----
    arr_out, rev_out = {}, {}
    for r in h["regions"]:
        for p in h["products"]:
            hist = [h["arr"][(m, r, p)] for m in last12]
            sum_open = sum(x["open"] for x in hist) or 1.0
            rates = {k: sum(x[k] for x in hist) / sum_open for k in ("exp", "con", "churn")}
            avg_new = _mean([x["new"] for x in hist])
            usage_ratio = sum(h["fin_cell"][(m, "4020", r, p)] for m in last12) / (
                sum(h["fin_cell"][(m, "4010", r, p)] for m in last12) or 1.0
            )
            ps_avg = _mean([h["fin_cell"][(m, "4030", r, p)] for m in last12])
            opening = hist[-1]["close"]
            series = {k: [] for k in ("open", "new", "exp", "con", "churn", "close")}
            rev_out[(r, p)] = {code: [0] * 12 for code in ("4010", "4020", "4030")}
            for i, m in enumerate(future):
                ly = shift(m, -12)
                new_ly = h["arr"][(ly, r, p)]["new"] if (ly, r, p) in h["arr"] else avg_new
                seas = min(2.5, max(0.3, new_ly / avg_new)) if avg_new > 0 else 1.0
                new = cents(avg_new * seas)
                o = cents(opening)
                exp, con, churn = (cents(opening * rates[k]) for k in ("exp", "con", "churn"))
                close = o + new + exp - con - churn
                for k, v in zip(series, (o, new, exp, con, churn, close), strict=True):
                    series[k].append(v)
                sub = (o + close) / 2 / 12  # cents: subscription = average ARR / 12
                rev_out[(r, p)]["4010"][i] = cents(sub / 100)
                usage = sub / 100 * usage_ratio * (1 + usage_adjustment)
                rev_out[(r, p)]["4020"][i] = cents(usage)
                ps_ly = h["fin_cell"].get((ly, "4030", r, p), ps_avg)
                rev_out[(r, p)]["4030"][i] = cents(ps_ly)
                opening = close / 100
            arr_out[(r, p)] = series
    revenue = [sum(rev_out[k][c][i] for k in rev_out for c in rev_codes) for i in range(12)]
    new_plus_exp = [sum(arr_out[k]["new"][i] + arr_out[k]["exp"][i] for k in arr_out) / 100 for i in range(12)]

    # ---- people ----
    hc_path = {}
    for d in h["departments"]:
        if not any(k[1] == d for k in h["hc"]):
            continue
        counts = [h["hc"][(m, d)] for m in last12]
        add = (counts[-1] - counts[0]) / max(1, len(counts) - 1)
        hc_path[d] = [counts[-1] + add * (i + 1) for i in range(12)]
    total_hc = [sum(hc_path[d][i] for d in hc_path) for i in range(12)]
    avg_total_hc = [(total_hc[i] + (total_hc[i - 1] if i else sum(h["hc"][(as_of, d)] for d in hc_path))) / 2 for i in range(12)]
    rd_key = next(k for k, v in h["departments"].items() if v == "Research & Development")
    avg_rd_hc = [(hc_path[rd_key][i] + (hc_path[rd_key][i - 1] if i else h["hc"][(as_of, rd_key)])) / 2 for i in range(12)]

    def last12_sum(code):
        return sum(h["fin_account"][(m, code)] for m in last12)

    def last12_hc(dept=None):
        return sum(sum(h["hc"][(m, d)] for d in (hc_path if dept is None else [dept])) for m in last12) or 1.0

    revenue_last12 = sum(sum(h["fin_account"][(m, c)] for c in rev_codes) for m in last12) or 1.0
    costs = {}
    for code, a in accounts.items():
        if a["rev"]:
            continue
        if code == COMMISSION:
            ratio = last12_sum(code) / (
                sum(
                    h["arr"][(m, r, p)]["new"] + h["arr"][(m, r, p)]["exp"]
                    for m in last12
                    for r in h["regions"]
                    for p in h["products"]
                )
                or 1.0
            )
            costs[code] = [cents(new_plus_exp[i] * ratio) for i in range(12)]
        elif a["type"] == "Payroll":
            d = a["dept"]
            cph = last12_sum(code) / last12_hc(d)
            costs[code] = [
                cents(cph * (hc_path[d][i] + (hc_path[d][i - 1] if i else h["hc"][(as_of, d)])) / 2) for i in range(12)
            ]
        elif code in PCT_OF_REVENUE:
            ratio = last12_sum(code) / revenue_last12
            costs[code] = [cents(revenue[i] / 100 * ratio) for i in range(12)]
        elif code in PER_HEAD_TOTAL:
            per_head = last12_sum(code) / last12_hc()
            costs[code] = [cents(per_head * avg_total_hc[i]) for i in range(12)]
        elif code in PER_HEAD_RD:
            per_head = last12_sum(code) / last12_hc(rd_key)
            costs[code] = [cents(per_head * avg_rd_hc[i]) for i in range(12)]
        else:  # fixed
            costs[code] = [cents(last12_sum(code) / len(last12))] * 12
    ebitda = [revenue[i] - sum(costs[c][i] for c in costs) for i in range(12)]

    # ---- cash ----
    capex_ratio = sorted(h["cash"][m]["capex"] / sum(h["fin_account"][(m, c)] for c in rev_codes) for m in last12)[
        len(last12) // 2
    ]
    opening = cents(h["cash"][as_of]["closing"])
    cash = {
        k: []
        for k in (
            "opening",
            "ebitda",
            "cashTaxes",
            "interest",
            "workingCapital",
            "operatingCashFlow",
            "capex",
            "freeCashFlow",
            "closing",
        )
    }
    for i in range(12):
        net_new = sum(arr_out[k]["close"][i] - arr_out[k]["open"][i] for k in arr_out)
        taxes = -cents(max(ebitda[i], 0) / 100 * TAX_RATE)
        interest = cents(opening / 100 * INTEREST_RATE / 12)
        wc = cents(net_new / 100 * WC_SHARE_OF_NET_NEW_ARR)
        ocf = ebitda[i] + taxes + interest + wc
        capex = cents(revenue[i] / 100 * capex_ratio)  # median capex / revenue of the last 12 months
        fcf = ocf - capex
        closing = opening + fcf
        for k, v in zip(cash, (opening, ebitda[i], taxes, interest, wc, ocf, capex, fcf, closing), strict=True):
            cash[k].append(v)
        opening = closing
    return {
        "future": future,
        "arr": arr_out,
        "rev": rev_out,
        "costs": costs,
        "revenue": revenue,
        "ebitda": ebitda,
        "hc": hc_path,
        "cash": cash,
    }


def naive_values(h: dict, future: list[int]) -> dict[str, list[float]]:
    """The Naive step in EUR per metric for the given forecast months (used to refresh stored sample versions)."""
    steps = _naive_and_statistical(h, future)["Naive"]
    return {metric: [v / 100 for v in values] for metric, values in steps.items()}


def _naive_and_statistical(h: dict, future: list[int]) -> dict:
    months, rev_codes = h["months"], [c for c, a in h["accounts"].items() if a["rev"]]
    revenue = {m: sum(h["fin_account"][(m, c)] for c in rev_codes) for m in months}
    ebitda = {m: h["cash"][m]["ebitda"] for m in months}
    closing_arr = {m: sum(v["close"] for k, v in h["arr"].items() if k[0] == m) for m in months}
    last = months[-1]
    # year-on-year growth over the months that have a same month a year earlier
    pairs = [(m, shift(m, -12)) for m in months if shift(m, -12) in revenue]
    growth = (sum(revenue[a] for a, _ in pairs) / sum(revenue[b] for _, b in pairs) - 1) if pairs else 0.0
    growth_e = (sum(ebitda[a] for a, _ in pairs) / (sum(ebitda[b] for _, b in pairs) or 1.0) - 1) if pairs else 0.0
    growth_e = max(-0.5, min(0.5, growth_e))
    monthly_arr = (closing_arr[last] / closing_arr[months[-7]]) ** (1 / 6) - 1 if len(months) >= 7 else 0.0
    naive = {"Revenue": [], "EBITDA": [], "ARR": []}
    statistical = {"Revenue": [], "EBITDA": [], "ARR": []}
    for i, m in enumerate(future):
        ly = shift(m, -12)
        # Naive benchmark = the last actual month repeated (a random walk), the same for Revenue, EBITDA and ARR.
        naive["Revenue"].append(cents(revenue[last]))
        naive["EBITDA"].append(cents(ebitda[last]))
        naive["ARR"].append(cents(closing_arr[last]))
        statistical["Revenue"].append(cents(revenue.get(ly, revenue[last]) * (1 + growth)))
        statistical["EBITDA"].append(cents(ebitda.get(ly, ebitda[last]) * (1 + growth_e)))
        statistical["ARR"].append(cents(closing_arr[last] * (1 + monthly_arr) ** (i + 1)))
    return {"Naive": naive, "Statistical": statistical}


def build_payload(h: dict, version_id: int, forecast_case: str = "Base", usage_adjustment: float = 0.0) -> dict:
    """The publish payload (FORECAST_STUDIO.md 4.9). The Final step includes the usage adjustment, DriversOnly does not."""
    final = calculate(h, usage_adjustment)
    drivers_only = calculate(h, 0.0) if usage_adjustment else final
    future = final["future"]
    regions, products = h["regions"], h["products"]

    def eur(values):
        return [v / 100 for v in values]

    pnl = []
    for (r, p), by_account in sorted(final["rev"].items()):
        for code in sorted(by_account):
            pnl.append(
                {
                    "accountCode": code,
                    "region": regions[r],
                    "product": products[p],
                    "department": None,
                    "amounts": eur(by_account[code]),
                }
            )
    for code in sorted(final["costs"]):
        pnl.append(
            {"accountCode": code, "region": None, "product": None, "department": None, "amounts": eur(final["costs"][code])}
        )
    arr = []
    for (r, p), s in sorted(final["arr"].items()):
        arr.append(
            {
                "region": regions[r],
                "product": products[p],
                "open": eur(s["open"]),
                "newBusiness": eur(s["new"]),
                "expansion": eur(s["exp"]),
                "contraction": eur(s["con"]),
                "churn": eur(s["churn"]),
                "close": eur(s["close"]),
            }
        )
    headcount = [
        {"department": h["departments"][d], "close": [int(round(v)) for v in path]} for d, path in sorted(final["hc"].items())
    ]
    cash = {k: eur(v) for k, v in final["cash"].items()}
    steps = _naive_and_statistical(h, future)
    closing_arr_final = [sum(s["close"][i] for s in final["arr"].values()) for i in range(12)]
    closing_arr_drivers = [sum(s["close"][i] for s in drivers_only["arr"].values()) for i in range(12)]
    steps["DriversOnly"] = {"Revenue": drivers_only["revenue"], "EBITDA": drivers_only["ebitda"], "ARR": closing_arr_drivers}
    steps["Final"] = {"Revenue": final["revenue"], "EBITDA": final["ebitda"], "ARR": closing_arr_final}
    steps = {step: {metric: eur(values) for metric, values in metrics.items()} for step, metrics in steps.items()}
    return {
        "versionId": version_id,
        "asOf": iso(h["as_of"]),
        "engineVersion": ENGINE_VERSION,
        "forecastCase": forecast_case,
        "months": [iso(m) for m in future],
        "pnl": pnl,
        "arr": arr,
        "headcount": headcount,
        "cash": cash,
        "steps": steps,
        "totals": {
            "revenue": sum(final["revenue"]) / 100,
            "ebitda": sum(final["ebitda"]) / 100,
            "closingArr": closing_arr_final[-1] / 100,
            "closingCash": final["cash"]["closing"][-1] / 100,
        },
    }
