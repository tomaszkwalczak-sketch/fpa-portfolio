"""Refreshes apps/landing/src/content/figures.json: the numbers drawn in the landing page's mini product previews.

    database\\.venv\\Scripts\\python apps\\landing\\tools\\refresh_figures.py          (writes the file)
    database\\.venv\\Scripts\\python apps\\landing\\tools\\refresh_figures.py --check  (prints the numbers, writes nothing)

READ-ONLY: it only runs SELECT statements against the database named by FINANCEHUB_CONN (database/.env, the local FinanceHub,
which has the same data as Azure). Nothing at build or deploy time touches a database: the file it writes is
committed. Run it by hand after the monthly roll (the 1st of the month) so the previews show the new as-of month,
then commit the changed file.

Where each number comes from (the landing page quotes no other number):
  report (Management report preview), all from the rpt views, scenario Actual unless said:
    revenue, last 12 months (LTM) and the 12 before   rpt.Financials x rpt.Account (IsRevenue = 1)
    EBITDA, LTM and the 12 months before              rpt.CashFlow.EBITDA
    cash at the as-of month end, and a year earlier   rpt.CashFlow.ClosingCash
    headcount, same two dates                         rpt.Headcount, all departments
    chart: monthly revenue, 9 actual months then 3 months of the forecast Base case; the line is the Budget
  studio (Forecast Studio preview): the system forecast cases Base, Upside and Downside (rpt.Scenario keys 3, 4, 5).
    Since milestone 5.0 they are the Forecast Studio engine's own results with the default drivers
    (apps/forecast-studio/api/app/case_sync.py). Plus:
    new ARR per month   average rpt.RecurringRevenue.NewBusinessARR, last 12 actual months (the "New ARR" default)
    headcount           as above
    EUR/USD             the last actual rate in demo.FxRate (USD per EUR)
  invoice (AI Invoice Studio preview): the first posted seed invoice in EUR whose first line was coded with confidence of 90%
    or more
    (rpt.ApInvoice, rpt.ApVendor, rpt.ApInvoiceLine, rpt.Account)
  reconciliation (Bank reconciliation preview): the first four open seed invoices (rpt.OpenInvoices); the bank side repeats their
    amounts, because a match means equal amounts, and the fourth has no bank line yet. Visitor uploads are never used.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "database" / "tools"))
import migrate  # noqa: E402

OUT = HERE.parent / "src" / "content" / "figures.json"
ACTUAL, BUDGET, BASE, UPSIDE, DOWNSIDE = 1, 2, 3, 4, 5


def select(conn, sql: str, *args) -> list[tuple]:
    if not sql.lstrip().upper().startswith(("SELECT", "WITH")):  # read-only by construction
        raise ValueError("this script may only run SELECT statements")
    return [tuple(r) for r in conn.cursor().execute(sql, *args).fetchall()]


def month_sort(year: int, month: int) -> int:
    return year * 100 + month


def shift(year: int, month: int, by: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + by
    return index // 12, index % 12 + 1


def label(ym: int) -> str:
    return date(ym // 100, ym % 100, 1).strftime("%b-%y")


def month_run(as_of: tuple[int, int], first: int, last: int) -> list[int]:
    """YearMonthSort values from `first` to `last` months after the as-of month (negative = before), both included."""
    return [month_sort(*shift(*as_of, i)) for i in range(first, last + 1)]


def by_month(conn, sql: str, scenario: int, months: list[int]) -> list[float]:
    rows = dict(select(conn, sql, scenario, months[0], months[-1]))
    missing = [m for m in months if m not in rows]
    if missing:
        raise RuntimeError(f"no data for scenario {scenario} in months {missing}")
    return [round(float(rows[m]), 2) for m in months]


REVENUE = (
    "SELECT d.YearMonthSort, SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
    "JOIN rpt.Date d ON d.DateKey = f.DateKey WHERE a.IsRevenue = 1 AND f.ScenarioKey = ? AND d.YearMonthSort BETWEEN ? AND ? "
    "GROUP BY d.YearMonthSort"
)
EBITDA = (
    "SELECT d.YearMonthSort, SUM(c.EBITDA) FROM rpt.CashFlow c JOIN rpt.Date d ON d.DateKey = c.DateKey "
    "WHERE c.ScenarioKey = ? AND d.YearMonthSort BETWEEN ? AND ? GROUP BY d.YearMonthSort"
)
CASH = (
    "SELECT d.YearMonthSort, SUM(c.ClosingCash) FROM rpt.CashFlow c JOIN rpt.Date d ON d.DateKey = c.DateKey "
    "WHERE c.ScenarioKey = ? AND d.YearMonthSort BETWEEN ? AND ? GROUP BY d.YearMonthSort"
)
HEADCOUNT = (
    "SELECT d.YearMonthSort, SUM(h.Headcount) FROM rpt.Headcount h JOIN rpt.Date d ON d.DateKey = h.DateKey "
    "WHERE h.ScenarioKey = ? AND d.YearMonthSort BETWEEN ? AND ? GROUP BY d.YearMonthSort"
)
NEW_ARR = (
    "SELECT d.YearMonthSort, SUM(r.NewBusinessARR) FROM rpt.RecurringRevenue r JOIN rpt.Date d ON d.DateKey = r.DateKey "
    "WHERE r.ScenarioKey = ? AND d.YearMonthSort BETWEEN ? AND ? GROUP BY d.YearMonthSort"
)


INVOICE = (
    "SELECT TOP 1 i.InvoiceNumber, v.VendorName, i.GrossAmount, a.AccountCode, a.Account, l.CodingConfidence "
    "FROM rpt.ApInvoice i JOIN rpt.ApVendor v ON v.VendorKey = i.VendorKey "
    "JOIN rpt.ApInvoiceLine l ON l.InvoiceKey = i.InvoiceKey AND l.LineNumber = 1 "
    "JOIN rpt.Account a ON a.AccountKey = l.AccountKey "
    "WHERE i.Source = 'Seed' AND i.Status = 'Posted' AND i.Currency = 'EUR' AND l.CodingConfidence >= 0.9 ORDER BY i.InvoiceKey"
)
OPEN_INVOICES = (
    "SELECT TOP 4 o.InvoiceNumber, o.VendorName, o.GrossAmount FROM rpt.OpenInvoices o "
    "JOIN rpt.ApInvoice i ON i.InvoiceKey = o.InvoiceKey WHERE i.Source = 'Seed' ORDER BY o.InvoiceKey"
)


def build(conn) -> dict:
    (as_of_date,) = select(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")[0]
    as_of = (as_of_date.year, as_of_date.month)
    ltm = month_run(as_of, -11, 0)
    prior_ltm = month_run(as_of, -23, -12)
    now, year_ago = ltm[-1], month_sort(*shift(*as_of, -12))  # the as-of month and the same month one year earlier
    forecast = month_run(as_of, 1, 12)

    revenue, revenue_prior = by_month(conn, REVENUE, ACTUAL, ltm), by_month(conn, REVENUE, ACTUAL, prior_ltm)
    ebitda, ebitda_prior = by_month(conn, EBITDA, ACTUAL, ltm), by_month(conn, EBITDA, ACTUAL, prior_ltm)
    cash = by_month(conn, CASH, ACTUAL, [year_ago, now])
    people = by_month(conn, HEADCOUNT, ACTUAL, [year_ago, now])
    new_arr = by_month(conn, NEW_ARR, ACTUAL, ltm)
    base = by_month(conn, REVENUE, BASE, forecast)

    chart_months = ltm[3:] + forecast[:3]  # 9 actual months, then 3 forecast months
    chart_revenue = revenue[3:] + base[:3]
    chart_budget = by_month(conn, REVENUE, BUDGET, chart_months)

    rates = select(
        conn,
        "SELECT TOP 1 RateToEur FROM demo.FxRate WHERE Currency = 'USD' AND DateKey <= ? ORDER BY DateKey DESC",
        int(as_of_date.strftime("%Y%m%d")),
    )
    if not rates:
        raise RuntimeError("no USD rate in demo.FxRate")
    fx = rates[0][0]

    invoices = select(conn, INVOICE)
    open_rows = select(conn, OPEN_INVOICES)
    if not invoices or len(open_rows) < 4:
        raise RuntimeError("the seed invoices the previews need were not found")
    number, vendor, gross, code, account, confidence = invoices[0]

    return {
        "asOf": as_of_date.isoformat(),
        "asOfLabel": label(now),
        "report": {
            "periodLabel": f"LTM {label(now)}",
            "revenueLtm": round(sum(revenue)),
            "revenuePriorLtm": round(sum(revenue_prior)),
            "ebitdaLtm": round(sum(ebitda)),
            "ebitdaPriorLtm": round(sum(ebitda_prior)),
            "cash": round(cash[1]),
            "cashYearAgo": round(cash[0]),
            "headcount": round(people[1]),
            "headcountYearAgo": round(people[0]),
            "chart": {
                "months": [label(m) for m in chart_months],
                "actualMonths": 9,
                "revenue": chart_revenue,
                "budget": chart_budget,
            },
        },
        "studio": {
            "historyMonths": [label(m) for m in ltm],
            "forecastMonths": [label(m) for m in forecast],
            "history": revenue,
            "base": base,
            "upside": by_month(conn, REVENUE, UPSIDE, forecast),
            "downside": by_month(conn, REVENUE, DOWNSIDE, forecast),
            "newArrPerMonth": round(sum(new_arr) / 12),
            "headcount": round(people[1]),
            "eurUsd": round(float(fx), 2),
        },
        "invoice": {
            "number": number,
            "vendor": vendor,
            "gross": round(float(gross), 2),
            "accountCode": code,
            "account": account,
            "confidence": round(float(confidence), 2),
        },
        "reconciliation": [{"invoice": n, "vendor": v, "amount": round(float(a), 2)} for n, v, a in open_rows],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="print the figures, write nothing")
    args = parser.parse_args(argv)
    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(ROOT / "database" / ".env")
    conn = migrate.connect()
    try:
        figures = build(conn)
    finally:
        conn.rollback()
        conn.close()
    text = json.dumps(figures, indent=2) + "\n"
    if args.check:
        print(text)
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {OUT.relative_to(ROOT)} (as of {figures['asOfLabel']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
