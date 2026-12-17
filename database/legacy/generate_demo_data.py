#!/usr/bin/env python
"""
Deterministic SYNTHETIC data generator for the FinanceAnalytics `demo` schema.

Fictional company: "Northwind Cloud Software" - a multinational B2B SaaS vendor
with roughly EUR 19M ARR at Oct-2024 growing to roughly EUR 29M at Sep-2026.

ALL DATA PRODUCED HERE IS SYNTHETIC. It does not describe any real company.

Timeline
  Actuals   : Oct-2024 .. Sep-2026 (24 months)
  Budget    : Oct-2024 .. Sep-2026 (24 months)
  Forecast  : Oct-2026 .. Sep-2027 (12 months) in three cases: Base/Upside/Downside

Outputs (written next to this script's ../sql folder)
  02_load_dimensions.sql
  03_load_facts.sql

Everything is integer arithmetic on euro / cent values after the random draws,
so ARR bridges, P&L totals and the cash roll-forward reconcile exactly.
Re-running the script always produces byte-identical output (fixed seeds).
"""
import calendar
import datetime as dt
import os
import random
import sys

SEED = 20261028
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "sql")

# --------------------------------------------------------------------------
# Calendar
# --------------------------------------------------------------------------
def month_end(y, m):
    return dt.date(y, m, calendar.monthrange(y, m)[1])

MONTHS = []
_y, _m = 2024, 10
for _ in range(36):
    MONTHS.append(month_end(_y, _m))
    _m += 1
    if _m > 12:
        _m, _y = 1, _y + 1
ACTUAL_N = 24          # months 0..23 are actuals
LAST_ACTUAL = MONTHS[ACTUAL_N - 1]


def dkey(d):
    return d.year * 10000 + d.month * 100 + d.day


def januaries_passed(i):
    """Number of 1-January step-ups that happened up to month index i (Oct-2024 = 0)."""
    return (i + 9) // 12      # Oct24..Dec24 -> 0 ; Jan25..Dec25 -> 1 ; ...


# --------------------------------------------------------------------------
# Dimensions
# --------------------------------------------------------------------------
SCENARIOS = [  # key, name, type, case, sort
    (1, "Actual", "Actual", "Actual", 1),
    (2, "Budget", "Budget", "Budget", 2),
    (3, "Forecast - Base", "Forecast", "Base", 3),
    (4, "Forecast - Upside", "Forecast", "Upside", 4),
    (5, "Forecast - Downside", "Forecast", "Downside", 5),
]

DEPARTMENTS = [  # key, name, function, sort
    (0, "Non-Departmental", "Revenue", 0),
    (1, "Sales", "Sales & Marketing", 1),
    (2, "Marketing", "Sales & Marketing", 2),
    (3, "Customer Success", "Cost of Goods Sold", 3),
    (4, "Professional Services", "Cost of Goods Sold", 4),
    (5, "Cloud Operations", "Cost of Goods Sold", 5),
    (6, "Research & Development", "Research & Development", 6),
    (7, "General & Administrative", "General & Administrative", 7),
]

# key, code, name, group, group_sort, cost_type, dept, is_revenue
ACCOUNTS = [
    (1, "4010", "Subscription Revenue", "Revenue", 1, "Revenue", 0, 1),
    (2, "4020", "Usage & Overage Revenue", "Revenue", 1, "Revenue", 0, 1),
    (3, "4030", "Professional Services Revenue", "Revenue", 1, "Revenue", 0, 1),
    (4, "5010", "Hosting & Infrastructure", "Cost of Goods Sold", 2, "Non-Payroll", 5, 0),
    (5, "5020", "Customer Success Payroll", "Cost of Goods Sold", 2, "Payroll", 3, 0),
    (6, "5030", "Third-Party Licenses", "Cost of Goods Sold", 2, "Non-Payroll", 5, 0),
    (7, "5040", "Services Delivery Payroll", "Cost of Goods Sold", 2, "Payroll", 4, 0),
    (8, "6010", "Sales Payroll", "Sales & Marketing", 3, "Payroll", 1, 0),
    (9, "6020", "Sales Commissions", "Sales & Marketing", 3, "Payroll", 1, 0),
    (10, "6030", "Marketing Payroll", "Sales & Marketing", 3, "Payroll", 2, 0),
    (11, "6040", "Marketing Programs", "Sales & Marketing", 3, "Non-Payroll", 2, 0),
    (12, "6050", "Travel & Events", "Sales & Marketing", 3, "Non-Payroll", 1, 0),
    (13, "6110", "R&D Payroll", "Research & Development", 4, "Payroll", 6, 0),
    (14, "6120", "R&D Tools & Cloud", "Research & Development", 4, "Non-Payroll", 6, 0),
    (15, "6210", "G&A Payroll", "General & Administrative", 5, "Payroll", 7, 0),
    (16, "6220", "Professional Fees", "General & Administrative", 5, "Non-Payroll", 7, 0),
    (17, "6230", "Rent & Facilities", "General & Administrative", 5, "Non-Payroll", 7, 0),
    (18, "6240", "Software & Other G&A", "General & Administrative", 5, "Non-Payroll", 7, 0),
]
ACC = {a[1]: a[0] for a in ACCOUNTS}      # code -> key
ACC_DEPT = {a[0]: a[6] for a in ACCOUNTS}  # key -> dept

PL_LINES = [  # key, code, name, type, sort, indent, is_subtotal
    (1, "REV", "Revenue", "Amount", 1, 0, 0),
    (2, "COGS", "Cost of Goods Sold", "Amount", 2, 1, 0),
    (3, "GP", "Gross Profit", "Amount", 3, 0, 1),
    (4, "GM", "Gross Margin %", "Percent", 4, 1, 0),
    (5, "SM", "Sales & Marketing", "Amount", 5, 1, 0),
    (6, "RD", "Research & Development", "Amount", 6, 1, 0),
    (7, "GA", "General & Administrative", "Amount", 7, 1, 0),
    (8, "OPEX", "Total Operating Expenses", "Amount", 8, 0, 1),
    (9, "EBITDA", "EBITDA", "Amount", 9, 0, 1),
    (10, "EM", "EBITDA Margin %", "Percent", 10, 1, 0),
]

REGIONS = {
    1: dict(name="EMEA", share=0.42, new=0.92, churn=1.00, travel=1.00, cloud=1.00),
    2: dict(name="North America", share=0.35, new=1.12, churn=0.90, travel=1.35, cloud=1.10),
    3: dict(name="APAC", share=0.16, new=1.15, churn=1.00, travel=1.45, cloud=1.05),
    4: dict(name="LATAM", share=0.07, new=0.95, churn=1.25, travel=1.20, cloud=0.95),
}
PRODUCTS = {
    1: dict(name="Core Platform", family="Platform", share=0.55, new=0.90, exp=0.90, churn=0.90, host=1.00, usage=1.00, rd=0.90),
    2: dict(name="Analytics Suite", family="Platform", share=0.30, new=1.10, exp=1.20, churn=1.00, host=1.40, usage=1.50, rd=1.30),
    3: dict(name="Automation Add-ons", family="Add-ons", share=0.15, new=1.45, exp=1.40, churn=1.20, host=0.80, usage=1.20, rd=1.10),
}
SEGMENTS = {
    1: dict(name="Enterprise", share=0.55, new=1.00, exp=1.30, churn=0.52, contr=0.60, arpa=95000, deal=68000, cs=1.50),
    2: dict(name="Mid-Market", share=0.30, new=1.05, exp=1.00, churn=1.07, contr=1.20, arpa=32000, deal=26000, cs=1.00),
    3: dict(name="SMB", share=0.15, new=0.90, exp=0.50, churn=2.26, contr=2.10, arpa=9000, deal=8200, cs=0.60),
}
CELLS = [(r, p, s) for r in REGIONS for p in PRODUCTS for s in SEGMENTS]

# seasonality, index = month-1
SEAS_NEW = [0.82, 0.90, 1.18, 0.88, 0.95, 1.15, 0.80, 0.78, 1.20, 0.95, 1.05, 1.34]
SEAS_EXP = [1.30, 0.95, 1.00, 0.92, 0.95, 1.00, 0.90, 0.88, 1.00, 0.95, 1.00, 1.15]
SEAS_UTIL = [0.92, 0.96, 1.02, 0.98, 1.00, 1.03, 0.95, 0.85, 1.03, 1.04, 1.03, 0.88]
SEAS_MKT = [0.80, 0.95, 1.15, 0.95, 1.00, 1.10, 0.80, 0.70, 1.20, 1.00, 1.05, 1.30]
SEAS_FEES = [0.8, 1.7, 1.9, 1.2, 0.8, 0.8, 0.7, 0.7, 0.9, 0.8, 0.8, 1.0]
SEAS_TRAVEL = [0.70, 0.90, 1.20, 1.00, 1.05, 1.15, 0.80, 0.70, 1.25, 1.10, 1.00, 0.85]
SEAS_CASH = [0.55, 0.15, -0.20, -0.10, -0.15, -0.10, -0.05, -0.15, -0.10, -0.05, -0.15, 0.30]

DEPT_HC0 = {1: 24, 2: 12, 3: 22, 4: 14, 6: 48, 7: 17}           # Oct-2024 opening heads
DEPT_CPH0 = {1: 8550, 2: 7750, 3: 6500, 4: 7250, 6: 9200, 7: 7950}  # EUR / head / month
DEPT_G = {1: 0.0128, 2: 0.0115, 3: 0.0140, 4: 0.0105, 6: 0.0105, 7: 0.0070}  # monthly growth
ARR0 = 19_000_000
CASH0 = 14_500_000 * 100   # cents

# normalisation so that base rates are ARR-weighted averages at the opening mix
def _norm(fn):
    return sum(REGIONS[r]["share"] * PRODUCTS[p]["share"] * SEGMENTS[s]["share"] * fn(r, p, s)
               for r, p, s in CELLS)

N_NEW = _norm(lambda r, p, s: REGIONS[r]["new"] * PRODUCTS[p]["new"] * SEGMENTS[s]["new"])
N_EXP = _norm(lambda r, p, s: PRODUCTS[p]["exp"] * SEGMENTS[s]["exp"])
N_CHURN = _norm(lambda r, p, s: REGIONS[r]["churn"] * PRODUCTS[p]["churn"] * SEGMENTS[s]["churn"])
N_CONTR = _norm(lambda r, p, s: SEGMENTS[s]["contr"])


def cell_mult(r, p, s):
    return dict(
        new=REGIONS[r]["new"] * PRODUCTS[p]["new"] * SEGMENTS[s]["new"] / N_NEW,
        exp=PRODUCTS[p]["exp"] * SEGMENTS[s]["exp"] / N_EXP,
        churn=REGIONS[r]["churn"] * PRODUCTS[p]["churn"] * SEGMENTS[s]["churn"] / N_CHURN,
        contr=SEGMENTS[s]["contr"] / N_CONTR,
    )

CM = {c: cell_mult(*c) for c in CELLS}

# --------------------------------------------------------------------------
# Scenario parameter sets
# --------------------------------------------------------------------------
def params(name):
    p = dict(
        name=name, noise=False, events=False,
        new_base=0.0128, new_decay=0.0032,   # trend multiplier = 1 - decay_per_year*(i/12)*... see new_trend
        exp_base=0.0112, churn_base=0.0040, contr_base=0.0016,
        new_mult=1.0, exp_mult=1.0, churn_mult=1.0,
        hosting0=0.0830, hosting_slope=0.00012, lic=0.0235,
        mkt=0.0735, comm=0.090, merit=0.035,
        hc_profile=lambda i: 1.0, usage_pct=0.035, rev_per_head=11400, dept_mult={},
        capex_pct=0.017, interest=0.024, tax_rate=0.10,
        fees_base=26000, rent_ph=500, sw_ph=360, travel_ph=430, rdtools_ph=640,
    )
    if name == "Actual":
        p.update(noise=True, events=True, merit=0.040, hosting0=0.0880, hosting_slope=0.00009,
                 lic=0.0250, mkt=0.0800, comm=0.0960, capex_pct=0.0185, rdtools_ph=700, travel_ph=480,
                 fees_base=31000, rent_ph=470, sw_ph=335,
                 dept_mult={1: 1.18, 2: 1.10, 3: 0.88, 4: 1.05, 6: 0.92, 7: 1.0},
                 new_base=0.0128,
                 hc_profile=lambda i: ([0.60] * 6 + [1.35] * 6 + [1.05] * 6 + [0.75] * 6)[i] if i < 24 else 1.0)
    elif name == "Budget":
        p.update(new_base=0.0123, hc_profile=lambda i: 1.0)
    elif name == "Forecast - Base":
        p.update(new_mult=1.04, exp_mult=1.0, churn_mult=1.02, hosting0=0.0880, hosting_slope=0.00010,
                 lic=0.0250, mkt=0.0790, comm=0.0950, rdtools_ph=700, travel_ph=480,
                 fees_base=31000, rent_ph=470, sw_ph=335, dept_mult={1: 1.10, 2: 1.05, 3: 0.95, 4: 1.0, 6: 0.95, 7: 1.0},
                 merit=0.040, hc_profile=lambda i: 1.25)
    elif name == "Forecast - Upside":
        p.update(new_mult=1.20, exp_mult=1.12, churn_mult=0.85, hosting0=0.0880, hosting_slope=0.00010,
                 lic=0.0250, comm=0.0950, rdtools_ph=700, travel_ph=480,
                 fees_base=31000, rent_ph=470, sw_ph=335, dept_mult={1: 1.10, 2: 1.05, 3: 0.95, 4: 1.0, 6: 0.95, 7: 1.0},
                 merit=0.040, hc_profile=lambda i: 1.25, mkt=0.0755)
    elif name == "Forecast - Downside":
        p.update(new_mult=0.78, exp_mult=0.88, churn_mult=1.30, hosting0=0.0880, hosting_slope=0.00010,
                 lic=0.0250, comm=0.0950, rdtools_ph=700, travel_ph=480,
                 fees_base=31000, rent_ph=470, sw_ph=335, dept_mult={1: 1.10, 2: 1.05, 3: 0.95, 4: 1.0, 6: 0.95, 7: 1.0},
                 merit=0.040, hc_profile=lambda i: 1.15, mkt=0.0750)
    return p


def new_trend(i):
    """Law of large numbers: new-logo intensity (as % of opening ARR) fades slowly."""
    return max(0.78, 1.0 - 0.0060 * i)


def event_mult(i, r, p, s):
    """Narrative events in actual months only (i = 0..23)."""
    e = dict(new=1.0, churn=1.0)
    if 6 <= i <= 8 and r == 2 and s == 1:        # Q2-2025 NA enterprise wins
        e["new"] *= 1.30
    if 16 <= i <= 20 and r == 1:                 # Feb-Jun 2026 EMEA softness
        e["new"] *= 0.78
    if 16 <= i <= 20 and s == 3:                 # SMB churn spike
        e["churn"] *= 1.45
    if 10 <= i <= 12 and p == 3:                 # Add-ons launch push
        e["new"] *= 1.20
    return e


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def alloc(total, weights):
    """Largest-remainder allocation of an integer (cents) across weights."""
    sw = float(sum(weights))
    if total == 0:
        return [0] * len(weights)
    if sw <= 0:
        weights = [1.0] * len(weights)
        sw = float(len(weights))
    raw = [total * w / sw for w in weights]
    base = [int(x // 1) if x >= 0 else -int((-x) // 1) for x in raw]
    rem = total - sum(base)
    order = sorted(range(len(weights)), key=lambda k: -(raw[k] - base[k]) if total > 0 else (raw[k] - base[k]))
    step = 1 if rem > 0 else -1
    for k in range(abs(rem)):
        base[order[k % len(order)]] += step
    return base


def money(c):
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}{c // 100}.{c % 100:02d}"


# --------------------------------------------------------------------------
# Simulation core
# --------------------------------------------------------------------------
def initial_state():
    arr, cust = {}, {}
    for c in CELLS:
        r, p, s = c
        share = REGIONS[r]["share"] * PRODUCTS[p]["share"] * SEGMENTS[s]["share"]
        arr[c] = int(round(ARR0 * share))
        cust[c] = max(1, int(round(arr[c] / SEGMENTS[s]["arpa"])))
    return dict(arr=arr, cust=cust,
                carry_new={c: 0.0 for c in CELLS}, carry_churn={c: 0.0 for c in CELLS},
                hc={d: float(v) for d, v in DEPT_HC0.items()}, cash=CASH0)


def clone_state(st):
    return dict(arr=dict(st["arr"]), cust=dict(st["cust"]),
                carry_new=dict(st["carry_new"]), carry_churn=dict(st["carry_churn"]),
                hc=dict(st["hc"]), cash=st["cash"])


def simulate(scn_key, scn_name, month_idx, state, rng):
    P = params(scn_name)
    fin, arr_rows, hc_rows, cash_rows = [], [], [], []
    st = state
    for i in month_idx:
        d = MONTHS[i]
        mo = d.month - 1
        # ---------------- ARR bridge per cell ----------------
        opening_total = sum(st["arr"].values())
        rows = {}
        for c in CELLS:
            r, p, s = c
            cm = CM[c]
            open_arr, open_c = st["arr"][c], st["cust"][c]
            ev = event_mult(i, r, p, s) if (P["events"] and i < ACTUAL_N) else dict(new=1.0, churn=1.0)
            exp_new = (open_arr * P["new_base"] * cm["new"] * SEAS_NEW[mo] * new_trend(i)
                       * P["new_mult"] * ev["new"])
            lam = exp_new / SEGMENTS[s]["deal"]
            if P["noise"]:
                lam *= rng.uniform(0.70, 1.30)
            st["carry_new"][c] += lam
            n_new = int(st["carry_new"][c])
            st["carry_new"][c] -= n_new
            if P["noise"]:
                new_arr = int(round(n_new * SEGMENTS[s]["deal"] * rng.uniform(0.85, 1.15)))
            elif scn_name == "Budget":
                new_arr = int(round(exp_new))
            else:
                new_arr = int(round(n_new * SEGMENTS[s]["deal"]))
            exp_arr = open_arr * P["exp_base"] * cm["exp"] * SEAS_EXP[mo] * P["exp_mult"]
            churn_arr = open_arr * P["churn_base"] * cm["churn"] * P["churn_mult"] * ev["churn"]
            contr_arr = open_arr * P["contr_base"] * cm["contr"]
            if P["noise"]:
                exp_arr *= rng.uniform(0.80, 1.20)
                churn_arr *= rng.uniform(0.55, 1.60)
                contr_arr *= rng.uniform(0.70, 1.30)
            exp_arr, churn_arr, contr_arr = int(round(exp_arr)), int(round(churn_arr)), int(round(contr_arr))
            close_arr = open_arr + new_arr + exp_arr - contr_arr - churn_arr
            arpa = open_arr / max(open_c, 1)
            st["carry_churn"][c] += churn_arr / max(arpa, 1.0)
            n_churn = int(st["carry_churn"][c])
            st["carry_churn"][c] -= n_churn
            n_churn = min(n_churn, max(open_c + n_new - 1, 0))
            close_c = open_c + n_new - n_churn
            rows[c] = (open_arr, new_arr, exp_arr, contr_arr, churn_arr, close_arr, open_c, n_new, n_churn, close_c)
            st["arr"][c], st["cust"][c] = close_arr, close_c
            arr_rows.append((dkey(d), scn_key, c[0], c[1], c[2]) + rows[c])
        closing_total = sum(v[5] for v in rows.values())

        # ---------------- Headcount ----------------
        prof = P["hc_profile"](i)
        hc = {}
        for dep, g in DEPT_G.items():
            gg = g * prof * P["dept_mult"].get(dep, 1.0)
            if P["noise"]:
                gg *= rng.uniform(0.6, 1.4)
            st["hc"][dep] += st["hc"][dep] * gg
            hc[dep] = int(round(st["hc"][dep]))
            hc_rows.append((dkey(d), scn_key, dep, hc[dep]))
        total_hc = sum(hc.values())

        jan = januaries_passed(i)
        infl = (1 + P["merit"]) ** jan
        nonpay_infl = (1.03) ** jan

        # ---------------- Revenue (cents) ----------------
        sub = {c: int(round((rows[c][0] + rows[c][5]) / 2 / 12 * 100)) for c in CELLS}
        sub_total = sum(sub.values())
        usage_total = int(round(sub_total * P["usage_pct"] * (1.08 if d.month in (10, 11, 12) else 0.97)))
        if P["noise"]:
            usage_total = int(round(usage_total * rng.uniform(0.93, 1.07)))
        usage = dict(zip(CELLS, alloc(usage_total, [sub[c] * PRODUCTS[c[1]]["usage"] for c in CELLS])))
        svc_total = int(round(hc[4] * P["rev_per_head"] * (1.03 ** jan) * SEAS_UTIL[mo] * 100))
        if P["noise"]:
            svc_total = int(round(svc_total * rng.uniform(0.95, 1.05)))
        svc = dict(zip(CELLS, alloc(svc_total, [rows[c][1] + rows[c][2] + 1 for c in CELLS])))
        rev = {c: sub[c] + usage[c] + svc[c] for c in CELLS}
        rev_total = sum(rev.values())
        cell_rev_w = [rev[c] for c in CELLS]
        cell_sub_w = [sub[c] for c in CELLS]
        cell_new_w = [rows[c][1] + 1 for c in CELLS]
        cell_bookings_w = [rows[c][1] + 0.5 * rows[c][2] + 1 for c in CELLS]

        # ---------------- Costs (cents) ----------------
        def u():
            return rng.uniform(0.985, 1.015) if P["noise"] else 1.0

        cost = {}
        cost[ACC["5010"]] = alloc(
            int(round((sub_total + usage_total) * max(P["hosting0"] - P["hosting_slope"] * i, 0.07) * (rng.uniform(0.96, 1.04) if P["noise"] else 1.0))),
            [sub[c] * PRODUCTS[c[1]]["host"] * REGIONS[c[0]]["cloud"] for c in CELLS])
        cost[ACC["5020"]] = alloc(int(round(hc[3] * DEPT_CPH0[3] * infl * u() * 100)),
                                  [(rows[c][5]) * SEGMENTS[c[2]]["cs"] for c in CELLS])
        cost[ACC["5030"]] = alloc(int(round(sub_total * P["lic"] * u())), cell_sub_w)
        cost[ACC["5040"]] = alloc(int(round(hc[4] * DEPT_CPH0[4] * infl * u() * 100)), [svc[c] + 1 for c in CELLS])
        cost[ACC["6010"]] = alloc(int(round(hc[1] * DEPT_CPH0[1] * infl * u() * 100)), cell_new_w)
        # commissions are computed per cell on bookings then summed (exactly reconcilable)
        comm_cells = [int(round((rows[c][1] + 0.5 * rows[c][2]) * P["comm"] * 100 * (rng.uniform(0.93, 1.07) if P["noise"] else 1.0)))
                      for c in CELLS]
        cost[ACC["6020"]] = comm_cells
        cost[ACC["6030"]] = alloc(int(round(hc[2] * DEPT_CPH0[2] * infl * u() * 100)), cell_new_w)
        cost[ACC["6040"]] = alloc(int(round(rev_total * P["mkt"] * SEAS_MKT[mo] * (rng.uniform(0.91, 1.09) if P["noise"] else 1.0))), cell_new_w)
        cost[ACC["6050"]] = alloc(int(round((hc[1] + hc[2]) * P["travel_ph"] * nonpay_infl * SEAS_TRAVEL[mo] * (rng.uniform(0.88, 1.12) if P["noise"] else 1.0) * 100)),
                                  [(rows[c][1] + 1) * REGIONS[c[0]]["travel"] for c in CELLS])
        cost[ACC["6110"]] = alloc(int(round(hc[6] * DEPT_CPH0[6] * infl * u() * 100)),
                                  [sub[c] * PRODUCTS[c[1]]["rd"] for c in CELLS])
        cost[ACC["6120"]] = alloc(int(round(hc[6] * P["rdtools_ph"] * nonpay_infl * (rng.uniform(0.93, 1.07) if P["noise"] else 1.0) * 100)),
                                  [sub[c] * PRODUCTS[c[1]]["rd"] for c in CELLS])
        cost[ACC["6210"]] = alloc(int(round(hc[7] * DEPT_CPH0[7] * infl * u() * 100)), cell_rev_w)
        cost[ACC["6220"]] = alloc(int(round(P["fees_base"] * nonpay_infl * SEAS_FEES[mo] * (rng.uniform(0.80, 1.20) if P["noise"] else 1.0) * 100)), cell_rev_w)
        cost[ACC["6230"]] = alloc(int(round(total_hc * P["rent_ph"] * nonpay_infl * 100)), cell_rev_w)
        cost[ACC["6240"]] = alloc(int(round(total_hc * P["sw_ph"] * nonpay_infl * (rng.uniform(0.95, 1.05) if P["noise"] else 1.0) * 100)), cell_rev_w)

        # ---------------- Emit fact rows ----------------
        ebitda = 0
        for ci, c in enumerate(CELLS):
            r, p, s = c
            for acc_key, val in ((1, sub[c]), (2, usage[c]), (3, svc[c])):
                if val:
                    fin.append((dkey(d), scn_key, acc_key, ACC_DEPT[acc_key], r, p, s, val))
                    ebitda += val
        for acc_key, vals in cost.items():
            for ci, c in enumerate(CELLS):
                v = vals[ci]
                if v:
                    fin.append((dkey(d), scn_key, acc_key, ACC_DEPT[acc_key], c[0], c[1], c[2], v))
                    ebitda -= v

        # ---------------- Cash flow ----------------
        opening_cash = st["cash"]
        taxes = -int(round(max(ebitda, 0) * P["tax_rate"]))
        interest = int(round(opening_cash * P["interest"] / 12))
        net_new = (closing_total - opening_total) * 100
        d_nwc = int(round(net_new * 0.15 + SEAS_CASH[mo] * opening_total / 12 * 100 * 0.12))
        if P["noise"]:
            d_nwc = int(round(d_nwc * rng.uniform(0.9, 1.1)))
        ocf = ebitda + taxes + interest + d_nwc
        capex = int(round(rev_total * P["capex_pct"] * (rng.uniform(0.8, 1.2) if P["noise"] else 1.0)))
        # lumpy fit-out spend
        if (scn_name == "Budget" and i == 6) or (scn_name == "Actual" and i == 8):
            capex += 16_500_000
        if (scn_name == "Budget" and i == 19) or (scn_name == "Actual" and i == 20):
            capex += 22_000_000
        fcf = ocf - capex
        closing_cash = opening_cash + fcf
        st["cash"] = closing_cash
        cash_rows.append((dkey(d), scn_key, opening_cash, ebitda, taxes, interest, d_nwc, ocf, capex, fcf, closing_cash))
    return fin, arr_rows, hc_rows, cash_rows, st


def run_all():
    base = initial_state()
    results = {}
    # Actual
    st_a = clone_state(base)
    results[1] = simulate(1, "Actual", range(0, 24), st_a, random.Random(SEED + 1))
    # Budget (starts from the same opening position as actuals)
    st_b = clone_state(base)
    results[2] = simulate(2, "Budget", range(0, 24), st_b, random.Random(SEED + 2))
    # Forecasts start from actual closing state
    for k, nm in ((3, "Forecast - Base"), (4, "Forecast - Upside"), (5, "Forecast - Downside")):
        st_f = clone_state(results[1][4])
        results[k] = simulate(k, nm, range(24, 36), st_f, random.Random(SEED + k))
    return results


# --------------------------------------------------------------------------
# Summary / self-checks
# --------------------------------------------------------------------------
def summarise(results):
    print("scenario | period | revenue | GM% | EBITDA | EBITDA% | closingARR | cash")
    for k, name in ((1, "Actual"), (2, "Budget"), (3, "Fcst Base"), (4, "Fcst Up"), (5, "Fcst Down")):
        fin, arr, hc, cash, _ = results[k]
        by_fy = {}
        for (dk, sk, acc, dep, r, p, s, v) in fin:
            fy = dk // 10000
            e = by_fy.setdefault(fy, dict(rev=0, cogs=0, cost=0))
            if acc <= 3:
                e["rev"] += v
            else:
                e["cost"] += v
                if acc <= 7:
                    e["cogs"] += v
        for fy, e in sorted(by_fy.items()):
            rev, cogs, cost = e["rev"], e["cogs"], e["cost"]
            print(f"{name:10s} {fy} rev={rev/1e8:7.2f}M  GM={100*(rev-cogs)/rev:5.1f}%  EBITDA={(rev-cost)/1e8:6.2f}M  "
                  f"({100*(rev-cost)/rev:5.1f}%)")
        last = max(r[0] for r in arr)
        print(f"{'':10s} closing ARR {sum(r[10] for r in arr if r[0]==last)/1e6:6.2f}M  "
              f"cash {cash[-1][10]/1e8:6.2f}M")


# --------------------------------------------------------------------------
# SQL writers
# --------------------------------------------------------------------------
def q(s):
    return "N'" + str(s).replace("'", "''") + "'"


def write_batches(f, table, cols, rows, fmt, batch=900):
    for i in range(0, len(rows), batch):
        chunk = rows[i:i + batch]
        f.write(f"INSERT INTO demo.{table} ({', '.join(cols)}) VALUES\n")
        f.write(",\n".join("(" + ", ".join(fmt(r)) + ")" for r in chunk))
        f.write(";\nGO\n")


def write_sql(results):
    os.makedirs(OUT_DIR, exist_ok=True)
    # ---------------- dimensions ----------------
    with open(os.path.join(OUT_DIR, "02_load_dimensions.sql"), "w", encoding="utf-8") as f:
        f.write("-- SYNTHETIC DATA: generated by scripts/generate_demo_data.py (seed %d)\n" % SEED)
        f.write("USE FinanceAnalytics;\nGO\nSET NOCOUNT ON;\nGO\n")
        write_batches(f, "Scenario", ["ScenarioKey", "Scenario", "ScenarioType", "ScenarioCase", "SortOrder"],
                      SCENARIOS, lambda r: [str(r[0]), q(r[1]), q(r[2]), q(r[3]), str(r[4])])
        write_batches(f, "Department", ["DepartmentKey", "Department", "CostFunction", "SortOrder"],
                      DEPARTMENTS, lambda r: [str(r[0]), q(r[1]), q(r[2]), str(r[3])])
        write_batches(f, "Account",
                      ["AccountKey", "AccountCode", "Account", "AccountGroup", "AccountGroupSort", "CostType", "DepartmentKey", "IsRevenue"],
                      ACCOUNTS, lambda r: [str(r[0]), q(r[1]), q(r[2]), q(r[3]), str(r[4]), q(r[5]), str(r[6]), str(r[7])])
        write_batches(f, "Region", ["RegionKey", "Region", "SortOrder"],
                      [(k, v["name"], k) for k, v in REGIONS.items()], lambda r: [str(r[0]), q(r[1]), str(r[2])])
        write_batches(f, "Product", ["ProductKey", "Product", "ProductFamily", "SortOrder"],
                      [(k, v["name"], v["family"], k) for k, v in PRODUCTS.items()],
                      lambda r: [str(r[0]), q(r[1]), q(r[2]), str(r[3])])
        write_batches(f, "CustomerSegment", ["SegmentKey", "CustomerSegment", "SortOrder"],
                      [(k, v["name"], k) for k, v in SEGMENTS.items()], lambda r: [str(r[0]), q(r[1]), str(r[2])])
        write_batches(f, "ProfitAndLossLine",
                      ["LineKey", "LineCode", "ProfitAndLossLine", "LineType", "SortOrder", "IndentLevel", "IsSubtotal"],
                      PL_LINES, lambda r: [str(r[0]), q(r[1]), q(r[2]), q(r[3]), str(r[4]), str(r[5]), str(r[6])])
        # date dimension (daily)
        days = []
        d = dt.date(2024, 10, 1)
        end = dt.date(2027, 9, 30)
        while d <= end:
            q_no = (d.month - 1) // 3 + 1
            days.append((
                dkey(d), d.isoformat(), d.year, f"Q{q_no}", f"FY{d.year} Q{q_no}", d.year * 10 + q_no,
                d.month, d.strftime("%B"), d.strftime("%b"), f"{d.strftime('%b')} {d.year}", d.year * 100 + d.month,
                d.day, 1 if d == month_end(d.year, d.month) else 0,
                "Actual" if d <= LAST_ACTUAL else "Forecast"))
            d += dt.timedelta(days=1)
        write_batches(f, "Date",
                      ["DateKey", "[Date]", "[Year]", "Quarter", "YearQuarter", "YearQuarterSort", "MonthNumber", "MonthName",
                       "MonthShort", "YearMonth", "YearMonthSort", "DayOfMonth", "IsMonthEnd", "PeriodType"],
                      days, lambda r: [str(r[0]), q(r[1]), str(r[2]), q(r[3]), q(r[4]), str(r[5]), str(r[6]), q(r[7]),
                                       q(r[8]), q(r[9]), str(r[10]), str(r[11]), str(r[12]), q(r[13])])
        f.write("INSERT INTO demo.SyntheticDataNotice (NoticeKey, Notice, Company, GeneratedBy, RandomSeed, ActualsThrough) VALUES "
                "(1, N'ALL DATA IN THE demo SCHEMA IS SYNTHETIC. It was generated algorithmically for demonstration purposes, "
                "describes a fictional company and must not be used for real financial decisions.', "
                "N'Northwind Cloud Software (fictional)', N'scripts/generate_demo_data.py', %d, '%s');\nGO\n" % (SEED, LAST_ACTUAL.isoformat()))
    # ---------------- facts ----------------
    fin, arr, hc, cash = [], [], [], []
    for k in sorted(results):
        a, b, c, e, _ = results[k]
        fin += a; arr += b; hc += c; cash += e
    with open(os.path.join(OUT_DIR, "03_load_facts.sql"), "w", encoding="utf-8") as f:
        f.write("-- SYNTHETIC DATA: generated by scripts/generate_demo_data.py (seed %d)\n" % SEED)
        f.write("USE FinanceAnalytics;\nGO\nSET NOCOUNT ON;\nGO\n")
        write_batches(f, "Financials",
                      ["DateKey", "ScenarioKey", "AccountKey", "DepartmentKey", "RegionKey", "ProductKey", "SegmentKey", "Amount"],
                      fin, lambda r: [str(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[4]), str(r[5]), str(r[6]), money(r[7])])
        write_batches(f, "RecurringRevenue",
                      ["DateKey", "ScenarioKey", "RegionKey", "ProductKey", "SegmentKey", "OpeningARR", "NewBusinessARR",
                       "ExpansionARR", "ContractionARR", "ChurnedARR", "ClosingARR", "OpeningCustomers", "NewCustomers",
                       "ChurnedCustomers", "ClosingCustomers"],
                      arr, lambda r: [str(x) for x in r])
        write_batches(f, "Headcount", ["DateKey", "ScenarioKey", "DepartmentKey", "Headcount"],
                      hc, lambda r: [str(x) for x in r])
        write_batches(f, "CashFlow",
                      ["DateKey", "ScenarioKey", "OpeningCash", "EBITDA", "CashTaxes", "InterestIncome",
                       "ChangeInWorkingCapital", "OperatingCashFlow", "CapitalExpenditure", "FreeCashFlow", "ClosingCash"],
                      cash, lambda r: [str(r[0]), str(r[1])] + [money(x) for x in r[2:]])
    return len(fin), len(arr), len(hc), len(cash)


if __name__ == "__main__":
    res = run_all()
    summarise(res)
    if "--write" in sys.argv:
        print("rows (financials, arr, headcount, cash):", write_sql(res))
