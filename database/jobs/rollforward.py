"""Monthly roll-forward job: append the next actual month and move the as-of month. History is never regenerated.

Usage (from the ``database`` folder)::

    python jobs/rollforward.py                # roll to the last fully closed calendar month (as of 1 Dec 2026: 2026-11)
    python jobs/rollforward.py --to 2026-12   # roll to a given month (tests)

For every month after ``demo.SyntheticDataNotice.ActualsThrough`` up to the target, in one transaction per month:
  * the new actual month = the system Base forecast of that month + a seeded deviation (rolllib.make_actual_month);
  * the three forecast cases lose that month, restart from the new actual closing balances and get one new far-end month
    (rolllib.rebase_window / extend_window; the far-end month is built from the case's row of the rolled month read BEFORE it is removed);
  * a new fiscal year (Oct-Sep) gets its Budget when it is missing (rolllib.create_budget);
  * capex, working capital, pipeline and FX rows are appended with the 1.2 rules, the open deals of the rolled month leave and
    a cohort three months ahead arrives, the Date table grows by one month, PeriodType and ActualsThrough move;
  * the working-capital settings in plan.Setting are recomputed.
No other existing row is touched. The official version of the new month is NOT made here: job-official
(apps/forecast-studio/api/app/official_job.py) publishes it with the app's engine. Every run writes a row to app.JobRun.
Running it twice gives the same result.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jobcommon  # noqa: E402
import load_settings  # noqa: E402
import rolllib as rl  # noqa: E402

JOB_NAME = "rollforward"
LOCK_NAME = "fpa-rollforward"
D = Decimal

FIN_COLUMNS = ["DateKey", "ScenarioKey", "AccountKey", "DepartmentKey", "RegionKey", "ProductKey", "SegmentKey", "Amount"]
FIN_TYPES = ["int"] * 7 + ["decimal(18,2)"]
ARR_COLUMNS = ["DateKey", "ScenarioKey", "RegionKey", "ProductKey", "SegmentKey", "OpeningARR", "NewBusinessARR", "ExpansionARR",
               "ContractionARR", "ChurnedARR", "ClosingARR", "OpeningCustomers", "NewCustomers", "ChurnedCustomers", "ClosingCustomers"]
ARR_TYPES = ["int"] * 5 + ["decimal(18,2)"] * 6 + ["int"] * 4
HC_COLUMNS, HC_TYPES = ["DateKey", "ScenarioKey", "DepartmentKey", "Headcount"], ["int"] * 4
CASH_COLUMNS = ["DateKey", "ScenarioKey", "OpeningCash", "EBITDA", "CashTaxes", "InterestIncome", "ChangeInWorkingCapital",
                "OperatingCashFlow", "CapitalExpenditure", "FreeCashFlow", "ClosingCash"]
CASH_TYPES = ["int", "int"] + ["decimal(18,2)"] * 9


class RollError(RuntimeError):
    pass


# ----------------------------------------------------------------------------------------------- SQL helpers
def insert_many(cursor, table: str, columns: list[str], types: list[str], rows: list[list]) -> None:
    if not rows:
        return
    import load_seed

    bulk = cursor.connection.cursor()  # a separate cursor: setinputsizes would stay on the caller's cursor otherwise
    bulk.fast_executemany = True
    bulk.setinputsizes([load_seed.input_size(t) for t in types])
    names = ", ".join(f"[{c}]" for c in columns)
    bulk.executemany(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' for _ in columns)})", rows)


def read_scenarios(cursor) -> dict:
    cursor.execute("SELECT ScenarioKey, ScenarioType, ScenarioCase FROM demo.Scenario")
    found = {"cases": {}}
    for key, kind, case in cursor.fetchall():
        if kind == "Forecast":
            found["cases"][case] = key
        else:
            found[kind] = key
    return found


def read_meta(cursor) -> rl.Meta:
    cursor.execute("SELECT AccountKey, AccountCode, IsRevenue, CostType, DepartmentKey FROM demo.Account")
    return rl.Meta({k: rl.Account(k, c, bool(r), t, d) for k, c, r, t, d in cursor.fetchall()})


def read_as_of(cursor) -> tuple[dt.date, int]:
    cursor.execute("SELECT ActualsThrough, RandomSeed FROM demo.SyntheticDataNotice")
    as_of, seed = cursor.fetchone()
    return as_of, int(seed)


def load_months(cursor, scenario: int, keys: list[int], meta: rl.Meta) -> dict[int, rl.Month]:
    """Read whole months (all four fact tables) of one scenario."""
    if not keys:
        return {}
    in_list = ",".join(str(k) for k in keys)
    months = {k: rl.Month(k, {}, {}, {}, None) for k in keys}
    cursor.execute(f"SELECT DateKey, AccountKey, RegionKey, ProductKey, SegmentKey, Amount FROM demo.Financials "
                   f"WHERE ScenarioKey = ? AND DateKey IN ({in_list})", scenario)
    for key, acc, r, p, s, amount in cursor.fetchall():
        months[key].fin[(acc, (r, p, s))] = amount
    cursor.execute(f"SELECT DateKey, RegionKey, ProductKey, SegmentKey, OpeningARR, NewBusinessARR, ExpansionARR, ContractionARR, ChurnedARR, "
                   f"ClosingARR, OpeningCustomers, NewCustomers, ChurnedCustomers, ClosingCustomers FROM demo.RecurringRevenue "
                   f"WHERE ScenarioKey = ? AND DateKey IN ({in_list})", scenario)
    for key, r, p, s, *values in cursor.fetchall():
        months[key].arr[(r, p, s)] = rl.Arr(*values)
    cursor.execute(f"SELECT DateKey, DepartmentKey, Headcount FROM demo.Headcount WHERE ScenarioKey = ? AND DateKey IN ({in_list})", scenario)
    for key, dept, n in cursor.fetchall():
        months[key].hc[dept] = n
    cursor.execute(f"SELECT DateKey, OpeningCash, EBITDA, CashTaxes, InterestIncome, ChangeInWorkingCapital, OperatingCashFlow, "
                   f"CapitalExpenditure, FreeCashFlow, ClosingCash FROM demo.CashFlow WHERE ScenarioKey = ? AND DateKey IN ({in_list})",
                   scenario)
    for key, *values in cursor.fetchall():
        months[key].cash = rl.Cash(*values)
    for key, month in months.items():
        if not (month.fin and month.arr and month.hc and month.cash):
            raise RollError(f"scenario {scenario} has no complete data for month {key}")
    return months


def delete_months(cursor, scenario: int, keys: list[int]) -> None:
    in_list = ",".join(str(k) for k in keys)
    for table in ("Financials", "RecurringRevenue", "Headcount", "CashFlow"):
        cursor.execute(f"DELETE FROM demo.{table} WHERE ScenarioKey = ? AND DateKey IN ({in_list})", scenario)


def write_months(cursor, scenario: int, months: list[rl.Month], meta: rl.Meta) -> None:
    fin, arr, hc, cash = [], [], [], []
    for m in months:
        for (acc, (r, p, s)), amount in sorted(m.fin.items()):
            fin.append([m.date_key, scenario, acc, meta.accounts[acc].department, r, p, s, amount])
        for (r, p, s), a in sorted(m.arr.items()):
            arr.append([m.date_key, scenario, r, p, s, a.open, a.new, a.exp, a.con, a.churn, a.close, a.open_c, a.new_c, a.churn_c,
                        a.close_c])
        for dept, n in sorted(m.hc.items()):
            hc.append([m.date_key, scenario, dept, n])
        c = m.cash
        cash.append([m.date_key, scenario, c.opening, c.ebitda, c.taxes, c.interest, c.wc, c.ocf, c.capex, c.fcf, c.closing])
    insert_many(cursor, "[demo].[Financials]", FIN_COLUMNS, FIN_TYPES, fin)
    insert_many(cursor, "[demo].[RecurringRevenue]", ARR_COLUMNS, ARR_TYPES, arr)
    insert_many(cursor, "[demo].[Headcount]", HC_COLUMNS, HC_TYPES, hc)
    insert_many(cursor, "[demo].[CashFlow]", CASH_COLUMNS, CASH_TYPES, cash)


# ----------------------------------------------------------------------------------------------- one month
def derived_rows(cursor, seed: int, actual_month: rl.Month, as_of_key: int, meta: rl.Meta, actual_key: int,
                 regions: dict[int, str]) -> dict:
    """Capex, WorkingCapital, Pipeline rows of the new actual month (the 1.2 rules). Reads the history, so the new actual month
    must already be in the tables."""
    mk = actual_month.date_key
    cursor.execute("SELECT DateKey, CapitalExpenditure FROM demo.CashFlow WHERE ScenarioKey = ?", actual_key)
    capex_by_month = {k: v for k, v in cursor.fetchall()}
    cursor.execute("SELECT f.DateKey, SUM(f.Amount) FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey "
                   "AND a.IsRevenue = 1 WHERE f.ScenarioKey = ? GROUP BY f.DateKey", actual_key)
    revenue_by_month = {k: v for k, v in cursor.fetchall()}
    cursor.execute("SELECT DateKey, SUM(Headcount) FROM demo.Headcount WHERE ScenarioKey = ? AND DateKey IN (?, ?) GROUP BY DateKey",
                   actual_key, mk, as_of_key)
    heads = {k: v for k, v in cursor.fetchall()}
    rate = rl.typical_capex_rate(capex_by_month, revenue_by_month)
    capex = [[mk, actual_key, name, amount]
             for name, amount in rl.capex_split(capex_by_month[mk], revenue_by_month[mk], heads[mk] - heads[as_of_key], rate)]

    cursor.execute("SELECT TOP 2 DateKey, SupplierSpend, AccountsReceivable, DeferredRevenue, AccountsPayable FROM demo.WorkingCapital "
                   "WHERE ScenarioKey = ? ORDER BY DateKey DESC", actual_key)
    last, before = cursor.fetchall()
    if last[0] != as_of_key:
        raise RollError("demo.WorkingCapital does not end at the as-of month")
    revenue = rl.revenue_total(actual_month, meta)
    sub_key = meta.key_of_code(rl.SUBSCRIPTION)
    subscription = sum((v for (acc, _), v in actual_month.fin.items() if acc == sub_key), D(0))
    spend = sum((v for (acc, _), v in actual_month.fin.items()
                 if not meta.accounts[acc].is_revenue and meta.accounts[acc].cost_type == "Non-Payroll"), D(0))
    wc = rl.working_capital_row({"ar": last[2], "dr": last[3], "ap": last[4]}, last[1], before[1], revenue, subscription,
                                sum((a.new for a in actual_month.arr.values()), D(0)),
                                sum((a.open for a in actual_month.arr.values()), D(0)), spend, actual_month.cash.wc)
    wc_row = [mk, actual_key] + [wc[c] for c in ("Billings", "CashCollected", "AccountsReceivable", "DeferredRevenue", "SupplierSpend",
                                                 "SupplierPayments", "AccountsPayable", "OtherWorkingCapital",
                                                 "OpeningAccountsReceivable", "OpeningDeferredRevenue", "OpeningAccountsPayable")]

    cursor.execute("SELECT DateKey, SUM(ClosingARR) FROM demo.RecurringRevenue WHERE ScenarioKey = ? GROUP BY DateKey ORDER BY DateKey",
                   actual_key)
    closings = cursor.fetchall()
    growth = (closings[-1][1] / closings[0][1]) ** (D(1) / (len(closings) - 1))
    won: dict[int, Decimal] = defaultdict(D)
    for (r, _, _), a in actual_month.arr.items():
        won[r] += a.new
    pipeline = rl.pipeline_rows(seed, mk, list(regions), won, growth)
    return {"capex": capex, "wc": wc_row, "pipeline": pipeline}


def ensure_budget(cursor, seed: int, mdate: dt.date, window_keys: list[int], base_before: dict[int, rl.Month], budget_key: int,
                  meta: rl.Meta) -> dict | None:
    """When the rolled month enters a new fiscal year (Oct-Sep) and that year's Budget is missing, create it from the Base window
    as it is before the roll. Returns a summary, or None when nothing was created (not a new year, or the Budget exists)."""
    if not rl.enters_new_fiscal_year(mdate):
        return None
    fy = rl.fiscal_year(mdate)
    keys = rl.fiscal_year_month_keys(fy)
    cursor.execute("SELECT COUNT(*) FROM demo.Financials WHERE ScenarioKey = ? AND DateKey = ?", budget_key, keys[-1])
    if cursor.fetchone()[0] > 0:
        return None
    if window_keys != keys:
        raise RollError(f"the Base window does not cover FY{fy}")
    last_budget = load_months(cursor, budget_key, [rl.shift_key(keys[0], -1)], meta)
    rows, target, achieved = rl.create_budget(seed, fy, [base_before[k] for k in keys], next(iter(last_budget.values())), meta)
    write_months(cursor, budget_key, rows, meta)
    return {"fiscal_year": fy, "target_stretch": float(target), "achieved_stretch": float(achieved)}


def roll_one_month(conn, mdate: dt.date, seed: int) -> dict:
    """Roll the database from the month before `mdate` to `mdate`, in ONE transaction. Returns a summary."""
    cursor = conn.cursor()
    mkey = rl.key_of(mdate)
    as_of, _ = read_as_of(cursor)
    as_of_key = rl.key_of(as_of)
    if rl.next_month_key(as_of_key) != mkey:
        raise RollError(f"{mdate} does not follow the as-of month {as_of}")
    scenarios, meta = read_scenarios(cursor), read_meta(cursor)
    actual_key, budget_key = scenarios["Actual"], scenarios["Budget"]
    window_keys = [rl.shift_key(as_of_key, i) for i in range(1, 13)]
    previous = load_months(cursor, actual_key, [as_of_key], meta)[as_of_key]
    cases = {name: load_months(cursor, key, window_keys, meta) for name, key in scenarios["cases"].items()}
    base_before = cases["Base"]
    actual_month = rl.make_actual_month(seed, base_before[mkey], previous, meta)

    far_key = rl.shift_key(mkey, 12)  # the new far-end month: 12 months after the rolled one
    far_year, far_month = far_key // 10000, far_key // 100 % 100
    summary = {"month": mdate.isoformat(), "far_end": far_key, "budget": None}

    # 1. the Date table grows by one month
    cursor.execute("SELECT COUNT(*) FROM demo.[Date] WHERE DateKey = ?", far_key)
    if cursor.fetchone()[0] == 0:
        insert_many(cursor, "[demo].[Date]",
                    ["DateKey", "Date", "Year", "Quarter", "YearQuarter", "YearQuarterSort", "MonthNumber", "MonthName", "MonthShort",
                     "YearMonth", "YearMonthSort", "DayOfMonth", "IsMonthEnd", "PeriodType"],
                    ["int", "date", "int", "str", "str", "int", "int", "str", "str", "str", "int", "int", "bit", "str"],
                    rl.date_rows(far_year, far_month))

    # 2. the Budget of a new fiscal year, from the Base window as it is BEFORE the roll (it is exactly Oct..Sep)
    summary["budget"] = ensure_budget(cursor, seed, mdate, window_keys, base_before, budget_key, meta)

    # 3. the new actual month
    write_months(cursor, actual_key, [actual_month], meta)

    # 4. the three forecast cases: remove the window, write the re-based months and the new far-end month
    rebased_cases = {}
    for name, key in scenarios["cases"].items():
        old = [cases[name][k] for k in window_keys]  # months m .. m+11 as they are BEFORE the roll
        case_m, window = old[0], old[1:]
        rebased = rl.rebase_window(case_m, window, actual_month, meta)
        extended = rl.extend_window(case_m, rebased[-1], previous, meta)  # built from case_m, read before the removal
        delete_months(cursor, key, window_keys)
        write_months(cursor, key, rebased + [extended], meta)
        rebased_cases[name] = rebased

    # 5. calendar and as-of
    cursor.execute("UPDATE demo.[Date] SET PeriodType = N'Actual' WHERE [Date] <= ? AND PeriodType <> N'Actual'", mdate)
    cursor.execute("UPDATE demo.SyntheticDataNotice SET ActualsThrough = ?", mdate)

    # 6. derived history
    cursor.execute("SELECT RegionKey, Region FROM demo.Region")
    regions = {k: v for k, v in cursor.fetchall()}
    derived = derived_rows(cursor, seed, actual_month, as_of_key, meta, actual_key, regions)
    insert_many(cursor, "[demo].[Capex]", ["DateKey", "ScenarioKey", "CapexCategory", "Amount"],
                ["int", "int", "str", "decimal(18,2)"], derived["capex"])
    insert_many(cursor, "[demo].[WorkingCapital]",
                ["DateKey", "ScenarioKey", "Billings", "CashCollected", "AccountsReceivable", "DeferredRevenue", "SupplierSpend",
                 "SupplierPayments", "AccountsPayable", "OtherWorkingCapital", "OpeningAccountsReceivable", "OpeningDeferredRevenue",
                 "OpeningAccountsPayable"], ["int", "int"] + ["decimal(18,2)"] * 11, [derived["wc"]])
    insert_many(cursor, "[demo].[Pipeline]", ["DateKey", "RegionKey", "PipelineCreatedARR", "WonARR", "LostARR", "AvgSalesCycleMonths"],
                ["int", "int", "decimal(18,2)", "decimal(18,2)", "decimal(18,2)", "decimal(4,1)"], derived["pipeline"])

    # 7. open deals: the ones expected to close up to the rolled month leave, a cohort three months ahead arrives
    cursor.execute("SELECT DealName FROM demo.PipelineDeal")
    used = {r[0] for r in cursor.fetchall()}
    cursor.execute("SELECT COALESCE(MAX(DealKey), 0) FROM demo.PipelineDeal")
    first_deal = cursor.fetchone()[0] + 1
    cursor.execute("SELECT MIN(DateKey) FROM demo.[Date] WHERE IsMonthEnd = 1")
    first_month = cursor.fetchone()[0]
    targets: dict[int, dict[tuple[int, int], Decimal]] = defaultdict(lambda: defaultdict(D))
    for (r, p, s), a in rebased_cases["Base"][2].arr.items():  # the re-based Base months start at m + 1, so index 2 is m + 3
        targets[r][(p, s)] += a.new
    cursor.execute("DELETE FROM demo.PipelineDeal WHERE ExpectedCloseDateKey <= ?", mkey)
    deals = rl.deal_cohort(seed, mkey, 3, regions, targets, first_month, used, first_deal)
    insert_many(cursor, "[demo].[PipelineDeal]",
                ["DealKey", "DealName", "RegionKey", "ProductKey", "SegmentKey", "CreatedDateKey", "ExpectedCloseDateKey", "Stage",
                 "Probability", "ARR"], ["int", "str", "int", "int", "int", "int", "int", "str", "decimal(5,4)", "decimal(18,2)"], deals)
    summary["deals_added"] = len(deals)

    # 8. FX for the new Date month
    cursor.execute("SELECT DateKey FROM demo.[Date] WHERE IsMonthEnd = 1 ORDER BY DateKey")
    month_ends = [r[0] for r in cursor.fetchall()]
    import derive_new_tables as derive

    fx = [r for r in derive.derive_fx({"seed": seed, "month_ends": month_ends}) if int(r[0]) == far_key]
    insert_many(cursor, "[demo].[FxRate]", ["DateKey", "Currency", "RateToEur"], ["int", "str", "decimal(9,6)"],
                [[int(a), b, D(c)] for a, b, c in fx])

    # 9. the working-capital settings
    load_settings.upsert(cursor, load_settings.derived_settings(cursor))
    conn.commit()
    return summary


# ----------------------------------------------------------------------------------------------- the run
def run(conn, target: dt.date | None = None, today: dt.date | None = None) -> dict:
    """One run of the job. `target` overrides the as-of rule (tests); `today` replaces the clock (tests)."""
    today = today or dt.datetime.now(dt.UTC).date()
    target = target or rl.last_closed_month(today)
    run_id = jobcommon.start_job_run(conn, JOB_NAME)
    if not jobcommon.take_lock(conn, LOCK_NAME):
        jobcommon.finish_job_run(conn, run_id, "Failed", "Another roll-forward is running; this run did nothing.")
        raise RollError("another roll-forward is running")
    result: dict = {"months": []}
    try:
        cursor = conn.cursor()
        as_of, seed = read_as_of(cursor)
        conn.commit()
        result["as_of_before"] = as_of.isoformat()
        for month in rl.months_between(as_of, target):
            result["months"].append(roll_one_month(conn, month, seed))
        cursor.execute("SELECT ActualsThrough FROM demo.SyntheticDataNotice")
        result["as_of_after"] = cursor.fetchone()[0].isoformat()
        conn.commit()
        rolled = ", ".join(m["month"][:7] for m in result["months"]) or "nothing to roll"
        message = f"as-of {result['as_of_before']} -> {result['as_of_after']} (target {target}); rolled: {rolled}"
        jobcommon.finish_job_run(conn, run_id, "Succeeded", message)
        result["message"] = message
        return result
    except Exception as exc:
        jobcommon.finish_job_run(conn, run_id, "Failed", f"{type(exc).__name__}: {exc}")
        raise
    finally:
        jobcommon.release_lock(conn, LOCK_NAME)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--to", help="roll to this month (YYYY-MM) instead of the last fully closed calendar month")
    args = parser.parse_args(argv)
    jobcommon.load_env()
    conn = jobcommon.connect()
    try:
        result = run(conn, rl.parse_month(args.to) if args.to else None)
    except RollError as exc:
        print(f"roll-forward stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(result["message"])
    for month in result["months"]:
        if month["budget"]:
            b = month["budget"]
            print(f"  budget FY{b['fiscal_year']} created: revenue {b['achieved_stretch']:+.2%} over Base (target {b['target_stretch']:+.2%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
