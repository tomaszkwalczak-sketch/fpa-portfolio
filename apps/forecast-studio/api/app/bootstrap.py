"""The data of GET /bootstrap in milestones 4.0 and 4.1a: the as-of month and the last actual month's revenue.
(The full bootstrap of FORECAST_STUDIO.md section 3 arrives with the shell in 4.1b.)"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from . import db

# ScenarioKey 1 = Actual (DATA_CONTRACT.md). Revenue is stored as a positive EUR amount.
_SQL = """
SELECT n.ActualsThrough,
       (SELECT COALESCE(SUM(f.Amount), 0)
          FROM [demo].[Financials] f
          JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey
         WHERE f.ScenarioKey = 1 AND a.IsRevenue = 1
           AND f.DateKey = YEAR(n.ActualsThrough) * 10000 + MONTH(n.ActualsThrough) * 100 + DAY(n.ActualsThrough))
FROM [demo].[SyntheticDataNotice] n
"""


def read_as_of_and_revenue() -> tuple[date, Decimal]:
    with db.connection() as conn:
        rows = conn.cursor().execute(_SQL).fetchall()
    if len(rows) != 1:
        raise RuntimeError("demo.SyntheticDataNotice must hold exactly one row.")
    return rows[0][0], Decimal(rows[0][1])
