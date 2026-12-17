# Number check, DAX against SQL (milestone 2.4 review round)

Open Power BI Desktop model (port 63370) against `FinanceHub` as-of 2026-11-30, run 2026-12-02 03:56. Every expected value is computed from the `rpt` views with SQL at run time. **1191 of 1191 values equal; 0 differ.**

| Page | Value | DAX | SQL | OK |
|---|---|---|---|---|
| Executive Overview | Revenue YTD (tile) | 5,408,986.99 | 5,408,986.99 | yes |
| Executive Overview | Revenue vs budget label | ▼ 2.5% vs budget | ▼ 2.5% vs budget | yes |
| Executive Overview | EBITDA YTD (tile) | 670,018.55 | 670,018.55 | yes |
| Executive Overview | EBITDA vs budget label | ▼ 13.8% vs budget | ▼ 13.8% vs budget | yes |
| Executive Overview | EBITDA margin YTD (tile) | 0.123871 | 0.123871 | yes |
| Executive Overview | EBITDA margin vs budget label | ▼ 1.6 pp vs budget | ▼ 1.6 pp vs budget | yes |
| Executive Overview | ARR closing (tile) | 28,955,783.00 | 28,955,783.00 | yes |
| Executive Overview | ARR vs last year label | ▲ 23.0% vs last year | ▲ 23.0% vs last year | yes |
| Executive Overview | Cash closing (tile) | 19,737,318.51 | 19,737,318.51 | yes |
| Executive Overview | Cash vs budget label | ▼ 8.4% vs budget | ▼ 8.4% vs budget | yes |
| Executive Overview | Table: Revenue actual | 5,408,986.99 | 5,408,986.99 | yes |
| Executive Overview | Table: Revenue budget | 5,548,449.55 | 5,548,449.55 | yes |
| Executive Overview | Table: Revenue variance | -139,462.56 | -139,462.56 | yes |
| Executive Overview | Table: Revenue variance % | -0.025135 | -0.025135 | yes |
| Executive Overview | Table: Revenue vs prior year % | 0.233219 | 0.233219 | yes |
| Executive Overview | Table: EBITDA actual | 670,018.55 | 670,018.55 | yes |
| Executive Overview | Table: EBITDA budget | 776,881.96 | 776,881.96 | yes |
| Executive Overview | Quarter axis label of the last quarter | FY27 Q1 (2 of 3 months) | FY27 Q1 (2 of 3 months) | yes |
| Executive Overview | Period caption | MTD Nov 2026  •  QTD Oct–Nov 2026  •  YTD Oct–Nov 2026  •  R12M Dec 2025–Nov 2026 | MTD Nov 2026  •  QTD Oct–Nov 2026  •  YTD Oct–Nov 2026  •  R12M Dec 2025–Nov 2026 | yes |
| P&L Analysis | Gross margin % actual (P&L table) | 0.769973 | 0.769973 | yes |
| P&L Analysis | EBITDA margin % actual (P&L table) | 0.123871 | 0.123871 | yes |
| P&L Analysis | EBITDA margin % budget (P&L table) | 0.140018 | 0.140018 | yes |
| P&L Analysis | Revenue actual (P&L table, year to date) | 5,408,986.99 | 5,408,986.99 | yes |
| P&L Analysis | EBITDA actual (P&L table, year to date) | 670,018.55 | 670,018.55 | yes |
| P&L Analysis | Cost breakdown total, basis = Month to date | 2,412,209.24 | 2,412,209.24 | yes |
| P&L Analysis | Cost breakdown R&D Payroll, basis = Month to date | 612,537.89 | 612,537.89 | yes |
| P&L Analysis | Cost breakdown total, basis = Quarter to date | 4,738,968.44 | 4,738,968.44 | yes |
| P&L Analysis | Cost breakdown R&D Payroll, basis = Quarter to date | 1,214,130.07 | 1,214,130.07 | yes |
| P&L Analysis | Cost breakdown total, basis = Year to date | 4,738,968.44 | 4,738,968.44 | yes |
| P&L Analysis | Cost breakdown R&D Payroll, basis = Year to date | 1,214,130.07 | 1,214,130.07 | yes |
| P&L Analysis | Cost breakdown total, basis = Rolling 12 months | 26,983,015.44 | 26,983,015.44 | yes |
| P&L Analysis | Cost breakdown R&D Payroll, basis = Rolling 12 months | 6,930,152.76 | 6,930,152.76 | yes |
| P&L Analysis | Cost breakdown total, no basis chosen (= year to date) | 4,738,968.44 | 4,738,968.44 | yes |
| P&L Analysis | Cost breakdown subtitle, basis = Rolling 12 months | Rolling 12 months, EUR M • follows the Period basis slicer • right-click an account to drill through | Rolling 12 months, EUR M • follows the Period basis slicer • right-click an account to drill through | yes |
| P&L Analysis | Cost breakdown R&D Payroll, year to date (axis value) | 1,214,130.07 | 1,214,130.07 | yes |
| Revenue & SaaS | ARR closing (tile) | 28,955,783.00 | 28,955,783.00 | yes |
| Revenue & SaaS | ARR vs last year label | ▲ 23.0% vs last year | ▲ 23.0% vs last year | yes |
| Revenue & SaaS | MRR closing (tile) | 2,412,981.92 | 2,412,981.92 | yes |
| Revenue & SaaS | MRR tile label (ARR vs budget) | ▼ 3.4% vs budget | ▼ 3.4% vs budget | yes |
| Revenue & SaaS | Net new ARR YTD (tile) | 811,611.00 | 811,611.00 | yes |
| Revenue & SaaS | Net new ARR YTD vs budget label | ▼ 20.0% vs budget | ▼ 20.0% vs budget | yes |
| Revenue & SaaS | Net revenue retention R12M (tile) | 1.080665 | 1.080665 | yes |
| Revenue & SaaS | Gross revenue retention R12M | 0.925412 | 0.925412 | yes |
| Revenue & SaaS | Retention tile label | GRR 92.5% (rolling 12m) | GRR 92.5% (rolling 12m) | yes |
| Revenue & SaaS | LTV : CAC (tile) | 4.402056 | 4.402056 | yes |
| Revenue & SaaS | CAC payback months | 18.248863 | 18.248863 | yes |
| Revenue & SaaS | Unit economics label | CAC payback 18.2 months | CAC payback 18.2 months | yes |
| Revenue & SaaS | ARR bridge: opening ARR (all months) | 19,000,000.00 | 19,000,000.00 | yes |
| Revenue & SaaS | ARR bridge: new business (all months) | 6,460,199.00 | 6,460,199.00 | yes |
| Revenue & SaaS | ARR bridge: expansion (all months) | 6,932,741.00 | 6,932,741.00 | yes |
| Revenue & SaaS | ARR bridge: contraction (all months) | 927,739.00 | 927,739.00 | yes |
| Revenue & SaaS | ARR bridge: churn (all months) | 2,509,418.00 | 2,509,418.00 | yes |
| Revenue & SaaS | ARR bridge: check (must be 0) | 0 | 0 | yes |
| Revenue & SaaS | Revenue by region YTD: EMEA | 2,189,943.88 | 2,189,943.88 | yes |
| Revenue & SaaS | Revenue by region budget YTD: EMEA | 2,243,140.05 | 2,243,140.05 | yes |
| Revenue & SaaS | Revenue by region YTD: North America | 2,007,243.91 | 2,007,243.91 | yes |
| Revenue & SaaS | Revenue by region budget YTD: North America | 2,034,787.32 | 2,034,787.32 | yes |
| Revenue & SaaS | Revenue by region YTD: APAC | 892,706.69 | 892,706.69 | yes |
| Revenue & SaaS | Revenue by region budget YTD: APAC | 916,618.72 | 916,618.72 | yes |
| Revenue & SaaS | Revenue by region YTD: LATAM | 319,092.51 | 319,092.51 | yes |
| Revenue & SaaS | Revenue by region budget YTD: LATAM | 353,903.46 | 353,903.46 | yes |
| Revenue & SaaS | Donut: revenue YTD of Enterprise | 3,306,273.33 | 3,306,273.33 | yes |
| Revenue & SaaS | Donut: share of Enterprise | 0.611256 | 0.611256 | yes |
| Revenue & SaaS | Donut: revenue YTD of Mid-Market | 1,573,505.06 | 1,573,505.06 | yes |
| Revenue & SaaS | Donut: share of Mid-Market | 0.290906 | 0.290906 | yes |
| Revenue & SaaS | Donut: revenue YTD of SMB | 529,208.60 | 529,208.60 | yes |
| Revenue & SaaS | Donut: share of SMB | 0.097839 | 0.097839 | yes |
| Revenue & SaaS | Donut with Enterprise chosen: value of Enterprise (all segments stay) | 3,306,273.33 | 3,306,273.33 | yes |
| Revenue & SaaS | Donut with Enterprise chosen: colour of Enterprise | #1E4E8C | #1E4E8C | yes |
| Revenue & SaaS | Donut with Enterprise chosen: value of Mid-Market (all segments stay) | 1,573,505.06 | 1,573,505.06 | yes |
| Revenue & SaaS | Donut with Enterprise chosen: colour of Mid-Market | #C3E8E8 | #C3E8E8 | yes |
| Revenue & SaaS | Donut with Enterprise chosen: value of SMB (all segments stay) | 529,208.60 | 529,208.60 | yes |
| Revenue & SaaS | Donut with Enterprise chosen: colour of SMB | #E3E7EE | #E3E7EE | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: value of Enterprise (all segments stay) | 3,306,273.33 | 3,306,273.33 | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: colour of Enterprise | #C9D6EA | #C9D6EA | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: value of Mid-Market (all segments stay) | 1,573,505.06 | 1,573,505.06 | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: colour of Mid-Market | #12A6A6 | #12A6A6 | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: value of SMB (all segments stay) | 529,208.60 | 529,208.60 | yes |
| Revenue & SaaS | Donut with Mid-Market chosen: colour of SMB | #E3E7EE | #E3E7EE | yes |
| Revenue & SaaS | Donut with SMB chosen: value of Enterprise (all segments stay) | 3,306,273.33 | 3,306,273.33 | yes |
| Revenue & SaaS | Donut with SMB chosen: colour of Enterprise | #C9D6EA | #C9D6EA | yes |
| Revenue & SaaS | Donut with SMB chosen: value of Mid-Market (all segments stay) | 1,573,505.06 | 1,573,505.06 | yes |
| Revenue & SaaS | Donut with SMB chosen: colour of Mid-Market | #C3E8E8 | #C3E8E8 | yes |
| Revenue & SaaS | Donut with SMB chosen: value of SMB (all segments stay) | 529,208.60 | 529,208.60 | yes |
| Revenue & SaaS | Donut with SMB chosen: colour of SMB | #8D9AB0 | #8D9AB0 | yes |
| Revenue & SaaS | Donut with nothing chosen: colour of SMB | #8D9AB0 | #8D9AB0 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202512 | 24,163,993.00, 24,876,881.00, 1.072812, 0.925159 | 24,163,993.00, 24,876,881.00, 1.072812, 0.925159 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202601 | 24,700,757.00, 25,351,731.00, 1.074562, 0.925675 | 24,700,757.00, 25,351,731.00, 1.074562, 0.925675 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202602 | 25,075,416.00, 25,755,590.00, 1.074499, 0.924499 | 25,075,416.00, 25,755,590.00, 1.074499, 0.924499 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202603 | 25,548,214.00, 26,261,483.00, 1.075239, 0.924453 | 25,548,214.00, 26,261,483.00, 1.075239, 0.924453 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202604 | 25,850,467.00, 26,663,923.00, 1.07627, 0.924291 | 25,850,467.00, 26,663,923.00, 1.07627, 0.924291 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202605 | 26,296,451.00, 27,102,116.00, 1.076143, 0.923361 | 26,296,451.00, 27,102,116.00, 1.076143, 0.923361 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202606 | 26,658,212.00, 27,622,674.00, 1.07563, 0.923164 | 26,658,212.00, 27,622,674.00, 1.07563, 0.923164 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202607 | 26,996,294.00, 28,013,761.00, 1.076523, 0.92338 | 26,996,294.00, 28,013,761.00, 1.076523, 0.92338 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202608 | 27,466,928.00, 28,397,211.00, 1.077026, 0.922855 | 27,466,928.00, 28,397,211.00, 1.077026, 0.922855 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202609 | 28,144,172.00, 28,954,999.00, 1.078236, 0.924094 | 28,144,172.00, 28,954,999.00, 1.078236, 0.924094 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202610 | 28,451,446.00, 29,339,710.00, 1.079914, 0.924744 | 28,451,446.00, 29,339,710.00, 1.079914, 0.924744 | yes |
| Revenue & SaaS | Trend charts with Nov 2026 chosen (month / ARR / budget / NRR / GRR) · 202611 | 28,955,783.00, 29,970,133.00, 1.080665, 0.925412 | 28,955,783.00, 29,970,133.00, 1.080665, 0.925412 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202507 | 22,000,833.00, 22,710,755.00, blank, blank | 22,000,833.00, 22,710,755.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202508 | 22,267,940.00, 23,024,236.00, blank, blank | 22,267,940.00, 23,024,236.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202509 | 22,848,675.00, 23,485,847.00, blank, blank | 22,848,675.00, 23,485,847.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202510 | 23,193,235.00, 23,874,673.00, 1.070607, 0.924526 | 23,193,235.00, 23,874,673.00, 1.070607, 0.924526 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202511 | 23,547,337.00, 24,310,692.00, 1.072443, 0.924375 | 23,547,337.00, 24,310,692.00, 1.072443, 0.924375 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202512 | 24,163,993.00, 24,876,881.00, 1.072812, 0.925159 | 24,163,993.00, 24,876,881.00, 1.072812, 0.925159 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202601 | 24,700,757.00, 25,351,731.00, 1.074562, 0.925675 | 24,700,757.00, 25,351,731.00, 1.074562, 0.925675 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202602 | 25,075,416.00, 25,755,590.00, 1.074499, 0.924499 | 25,075,416.00, 25,755,590.00, 1.074499, 0.924499 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202603 | 25,548,214.00, 26,261,483.00, 1.075239, 0.924453 | 25,548,214.00, 26,261,483.00, 1.075239, 0.924453 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202604 | 25,850,467.00, 26,663,923.00, 1.07627, 0.924291 | 25,850,467.00, 26,663,923.00, 1.07627, 0.924291 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202605 | 26,296,451.00, 27,102,116.00, 1.076143, 0.923361 | 26,296,451.00, 27,102,116.00, 1.076143, 0.923361 | yes |
| Revenue & SaaS | Trend charts with Jun 2026 chosen (month / ARR / budget / NRR / GRR) · 202606 | 26,658,212.00, 27,622,674.00, 1.07563, 0.923164 | 26,658,212.00, 27,622,674.00, 1.07563, 0.923164 | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202410 | 19,104,584.00, 19,317,774.00, blank, blank | 19,104,584.00, 19,317,774.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202411 | 19,259,443.00, 19,675,084.00, blank, blank | 19,259,443.00, 19,675,084.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202412 | 19,634,616.00, 20,141,379.00, blank, blank | 19,634,616.00, 20,141,379.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202501 | 19,935,002.00, 20,525,447.00, blank, blank | 19,935,002.00, 20,525,447.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202502 | 20,229,654.00, 20,855,597.00, blank, blank | 20,229,654.00, 20,855,597.00, blank, blank | yes |
| Revenue & SaaS | Trend charts with Mar 2025 chosen (month / ARR / budget / NRR / GRR) · 202503 | 20,649,527.00, 21,272,657.00, blank, blank | 20,649,527.00, 21,272,657.00, blank, blank | yes |
| Revenue & SaaS | Trend window with no month chosen: number of months | 26 | 26 | yes |
| Revenue & SaaS | Trend window with FY chosen (FY27): number of months | 2 | 2 | yes |
| Revenue & SaaS | Retention subtitle with March 2025 chosen (history too short) | No retention for Mar 2025: it needs 12 months of history, the first month with data is Oct 2025 | No retention for Mar 2025: it needs 12 months of history, the first month with data is Oct 2025 | yes |
| Revenue & SaaS | ARR trend subtitle with Mar 2025 chosen (data starts inside the window) | Closing ARR, EUR M • hover for MRR • 12 months ending Mar 2025 (data starts Oct 2024) | Closing ARR, EUR M • hover for MRR • 12 months ending Mar 2025 (data starts Oct 2024) | yes |
| Revenue & SaaS | Retention subtitle, no month chosen | Rolling 12 months • dashed line = 100% • first month with data: Oct 2025 | Rolling 12 months • dashed line = 100% • first month with data: Oct 2025 | yes |
| Revenue & SaaS | ARR trend subtitle with Nov chosen | Closing ARR, EUR M • hover for MRR • 12 months ending Nov 2026 | Closing ARR, EUR M • hover for MRR • 12 months ending Nov 2026 | yes |
| Cost & Profitability | Total costs YTD (tile) | 4,738,968.44 | 4,738,968.44 | yes |
| Cost & Profitability | Total costs vs budget label | ▼ 0.7% vs budget | ▼ 0.7% vs budget | yes |
| Cost & Profitability | Payroll YTD (tile) | 3,273,131.85 | 3,273,131.85 | yes |
| Cost & Profitability | Payroll share label | 69.1% of total costs | 69.1% of total costs | yes |
| Cost & Profitability | Gross margin YTD (tile) | 0.769973 | 0.769973 | yes |
| Cost & Profitability | Gross margin vs budget label | ▼ 0.2 pp vs budget | ▼ 0.2 pp vs budget | yes |
| Cost & Profitability | Headcount closing (tile) | 183.00 | 183.00 | yes |
| Cost & Profitability | Headcount vs budget label | ▲ 1 vs budget | ▲ 1 vs budget | yes |
| Forecast & Scenarios | Revenue next 12 months (tile, Base) | 36,563,458.34 | 36,563,458.34 | yes |
| Forecast & Scenarios | Revenue next 12 months label | ▲ 22.7% vs last 12 months | ▲ 22.7% vs last 12 months | yes |
| Forecast & Scenarios | EBITDA next 12 months (tile, Base) | 4,172,317.06 | 4,172,317.06 | yes |
| Forecast & Scenarios | EBITDA next 12 months label | ▲ 48.6% vs last 12 months | ▲ 48.6% vs last 12 months | yes |
| Forecast & Scenarios | ARR at the end of the horizon (tile) | 35,882,104.00 | 35,882,104.00 | yes |
| Forecast & Scenarios | ARR horizon label | ▲ 23.9% vs Nov 2026 | ▲ 23.9% vs Nov 2026 | yes |
| Forecast & Scenarios | Cash at the end of the horizon (tile) | 24,397,215.14 | 24,397,215.14 | yes |
| Forecast & Scenarios | Cash horizon label | ▲ 23.6% vs Nov 2026 | ▲ 23.6% vs Nov 2026 | yes |
| Forecast & Scenarios | Page subtitle | Twelve-month outlook (Dec 2026 - Nov 2027) in three cases, with revenue and cost sensitivity | Twelve-month outlook (Dec 2026 - Nov 2027) in three cases, with revenue and cost sensitivity | yes |
| Forecast & Scenarios | ARR tile title | ARR · NOV 2027 | ARR · NOV 2027 | yes |
| Forecast & Scenarios | Scenario comparison Base: revenue | 36,563,458.34 | 36,563,458.34 | yes |
| Forecast & Scenarios | Scenario comparison Base: EBITDA | 4,172,317.06 | 4,172,317.06 | yes |
| Forecast & Scenarios | Scenario comparison Base: EBITDA % | 0.114112 | 0.114112 | yes |
| Forecast & Scenarios | Scenario comparison Upside: revenue | 37,307,332.66 | 37,307,332.66 | yes |
| Forecast & Scenarios | Scenario comparison Upside: EBITDA | 4,798,633.46 | 4,798,633.46 | yes |
| Forecast & Scenarios | Scenario comparison Upside: EBITDA % | 0.128624 | 0.128624 | yes |
| Forecast & Scenarios | Scenario comparison Downside: revenue | 35,436,848.19 | 35,436,848.19 | yes |
| Forecast & Scenarios | Scenario comparison Downside: EBITDA | 3,729,815.04 | 3,729,815.04 | yes |
| Forecast & Scenarios | Scenario comparison Downside: EBITDA % | 0.105252 | 0.105252 | yes |
| Forecast & Scenarios | Line charts: months in the window | 24 | 24 | yes |
| Forecast & Scenarios | Line charts: first month | 202,512.00 | 202,512.00 | yes |
| Forecast & Scenarios | Line charts: last month | 202,711.00 | 202,711.00 | yes |
| Forecast & Scenarios | Line charts subtitle | EUR M per month • last 12 actual months (to Nov 2026) and the 12 forecast months (from Dec 2026) | EUR M per month • last 12 actual months (to Nov 2026) and the 12 forecast months (from Dec 2026) | yes |
| Forecast & Scenarios | Revenue (actual) Nov 2026 | 2,727,712.59 | 2,727,712.59 | yes |
| Forecast & Scenarios | Revenue (base) Dec 2026 | 2,739,789.19 | 2,739,789.19 | yes |
| Forecast & Scenarios | Revenue (upside) Dec 2026 | 2,738,305.02 | 2,738,305.02 | yes |
| Forecast & Scenarios | Revenue (downside) Dec 2026 | 2,733,798.19 | 2,733,798.19 | yes |
| Forecast & Scenarios | Cash balance (base) Dec 2026 | 20,131,772.17 | 20,131,772.17 | yes |
| Forecast & Scenarios | Cash balance (upside) Dec 2026 | 20,144,208.97 | 20,144,208.97 | yes |
| Forecast & Scenarios | Cash balance (downside) Dec 2026 | 20,126,277.85 | 20,126,277.85 | yes |
| Forecast & Scenarios | Revenue (base) Nov 2027 | 3,349,345.61 | 3,349,345.61 | yes |
| Forecast & Scenarios | Revenue (upside) Nov 2027 | 3,486,067.98 | 3,486,067.98 | yes |
| Forecast & Scenarios | Revenue (downside) Nov 2027 | 3,171,121.85 | 3,171,121.85 | yes |
| Forecast & Scenarios | Cash balance (base) Nov 2027 | 24,397,215.14 | 24,397,215.14 | yes |
| Forecast & Scenarios | Cash balance (upside) Nov 2027 | 25,200,448.58 | 25,200,448.58 | yes |
| Forecast & Scenarios | Cash balance (downside) Nov 2027 | 23,687,626.80 | 23,687,626.80 | yes |
| Forecast & Scenarios | Cash balance (actual) Nov 2026 | 19,737,318.51 | 19,737,318.51 | yes |
| Forecast & Scenarios | Cash balance (budget) Nov 2027 | blank | blank | yes |
| Forecast & Scenarios | Revenue R12M at Nov 2026 (columns) | 29,790,349.86 | 29,790,349.86 | yes |
| Forecast & Scenarios | EBITDA R12M at Nov 2026 (line) | 2,807,334.42 | 2,807,334.42 | yes |
| Forecast & Scenarios | EBITDA margin R12M at Nov 2026 (line label) | 0.094236 | 0.094236 | yes |
| Forecast & Scenarios | Revenue R12M at Nov 2027 (columns) | 36,563,458.34 | 36,563,458.34 | yes |
| Forecast & Scenarios | EBITDA R12M at Nov 2027 (line) | 4,172,317.06 | 4,172,317.06 | yes |
| Forecast & Scenarios | EBITDA margin R12M at Nov 2027 (line label) | 0.114112 | 0.114112 | yes |
| Forecast & Scenarios | Rolling 12-month chart subtitle | Columns = revenue R12M (left axis, EUR M) • line = EBITDA R12M (right axis, own scale), labelled with its margin % (EBITDA R12M ÷ revenue R12M) • Dec 2026 onward = forecast | Columns = revenue R12M (left axis, EUR M) • line = EBITDA R12M (right axis, own scale), labelled with its margin % (EBITDA R12M ÷ revenue R12M) • Dec 2026 onward = forecast | yes |
| Forecast Versions | Versions published (tile) | 6 | 6 | yes |
| Forecast Versions | Latest version (tile) | ★ FC Dec-26 | ★ FC Dec-26 | yes |
| Forecast Versions | Published versions table: FC Jul-26 revenue 12m | 32,663,356.02 | 32,663,356.02 | yes |
| Forecast Versions | Published versions table: FC Jul-26 EBITDA 12m | 4,117,710.66 | 4,117,710.66 | yes |
| Forecast Versions | Published versions table: FC Jul-26 EBITDA margin | 0.126065 | 0.126065 | yes |
| Forecast Versions | Published versions table: FC Jul-26 ARR at end | 31,956,895.61 | 31,956,895.61 | yes |
| Forecast Versions | Published versions table: FC Jul-26 cash at end | 22,634,914.80 | 22,634,914.80 | yes |
| Forecast Versions | Published versions table: FC Aug-26 revenue 12m | 33,127,362.80 | 33,127,362.80 | yes |
| Forecast Versions | Published versions table: FC Aug-26 EBITDA 12m | 4,083,971.98 | 4,083,971.98 | yes |
| Forecast Versions | Published versions table: FC Aug-26 EBITDA margin | 0.123281 | 0.123281 | yes |
| Forecast Versions | Published versions table: FC Aug-26 ARR at end | 32,402,347.49 | 32,402,347.49 | yes |
| Forecast Versions | Published versions table: FC Aug-26 cash at end | 22,913,451.54 | 22,913,451.54 | yes |
| Forecast Versions | Published versions table: FC Sep-26 revenue 12m | 33,831,464.57 | 33,831,464.57 | yes |
| Forecast Versions | Published versions table: FC Sep-26 EBITDA 12m | 4,696,515.79 | 4,696,515.79 | yes |
| Forecast Versions | Published versions table: FC Sep-26 EBITDA margin | 0.138821 | 0.138821 | yes |
| Forecast Versions | Published versions table: FC Sep-26 ARR at end | 33,105,821.13 | 33,105,821.13 | yes |
| Forecast Versions | Published versions table: FC Sep-26 cash at end | 23,814,685.55 | 23,814,685.55 | yes |
| Forecast Versions | Published versions table: FC Oct-26 revenue 12m | 34,462,034.14 | 34,462,034.14 | yes |
| Forecast Versions | Published versions table: FC Oct-26 EBITDA 12m | 4,847,587.15 | 4,847,587.15 | yes |
| Forecast Versions | Published versions table: FC Oct-26 EBITDA margin | 0.140665 | 0.140665 | yes |
| Forecast Versions | Published versions table: FC Oct-26 ARR at end | 33,836,036.56 | 33,836,036.56 | yes |
| Forecast Versions | Published versions table: FC Oct-26 cash at end | 24,189,038.51 | 24,189,038.51 | yes |
| Forecast Versions | Published versions table: FC Nov-26 revenue 12m | 34,877,924.65 | 34,877,924.65 | yes |
| Forecast Versions | Published versions table: FC Nov-26 EBITDA 12m | 4,943,983.88 | 4,943,983.88 | yes |
| Forecast Versions | Published versions table: FC Nov-26 EBITDA margin | 0.141751 | 0.141751 | yes |
| Forecast Versions | Published versions table: FC Nov-26 ARR at end | 34,107,474.49 | 34,107,474.49 | yes |
| Forecast Versions | Published versions table: FC Nov-26 cash at end | 24,605,255.87 | 24,605,255.87 | yes |
| Forecast Versions | Published versions table: FC Dec-26 revenue 12m | 35,582,149.05 | 35,582,149.05 | yes |
| Forecast Versions | Published versions table: FC Dec-26 EBITDA 12m | 4,801,301.23 | 4,801,301.23 | yes |
| Forecast Versions | Published versions table: FC Dec-26 EBITDA margin | 0.134936 | 0.134936 | yes |
| Forecast Versions | Published versions table: FC Dec-26 ARR at end | 34,805,280.03 | 34,805,280.03 | yes |
| Forecast Versions | Published versions table: FC Dec-26 cash at end | 24,818,491.48 | 24,818,491.48 | yes |
| Forecast Versions | Newest version: published at (UTC) | published 2026-12-01 19:52 UTC · visible after refresh | published 2026-12-01 19:52 UTC · visible after refresh | yes |
| Forecast Versions | WAPE naive, FC Jul-26, Revenue | 0.038657 | 0.038657 | yes |
| Forecast Versions | WAPE statistical, FC Jul-26, Revenue | 0.003801 | 0.003801 | yes |
| Forecast Versions | WAPE published, FC Jul-26, Revenue | 0.019058 | 0.019058 | yes |
| Forecast Versions | Value added (pp), FC Jul-26, Revenue | -1.52569 | -1.52569 | yes |
| Forecast Versions | Error chart value (Naive), FC Jul-26, Revenue | 0.038657 | 0.038657 | yes |
| Forecast Versions | Error chart value (Statistical), FC Jul-26, Revenue | 0.003801 | 0.003801 | yes |
| Forecast Versions | Error chart value (Published), FC Jul-26, Revenue | 0.019058 | 0.019058 | yes |
| Forecast Versions | WAPE naive, FC Jul-26, EBITDA | 0.196774 | 0.196774 | yes |
| Forecast Versions | WAPE statistical, FC Jul-26, EBITDA | 0.108014 | 0.108014 | yes |
| Forecast Versions | WAPE published, FC Jul-26, EBITDA | 0.139676 | 0.139676 | yes |
| Forecast Versions | Value added (pp), FC Jul-26, EBITDA | -3.166215 | -3.166215 | yes |
| Forecast Versions | Error chart value (Naive), FC Jul-26, EBITDA | 0.196774 | 0.196774 | yes |
| Forecast Versions | Error chart value (Statistical), FC Jul-26, EBITDA | 0.108014 | 0.108014 | yes |
| Forecast Versions | Error chart value (Published), FC Jul-26, EBITDA | 0.139676 | 0.139676 | yes |
| Forecast Versions | WAPE naive, FC Jul-26, ARR | 0.04802 | 0.04802 | yes |
| Forecast Versions | WAPE statistical, FC Jul-26, ARR | 0.002564 | 0.002564 | yes |
| Forecast Versions | WAPE published, FC Jul-26, ARR | 0.004561 | 0.004561 | yes |
| Forecast Versions | Value added (pp), FC Jul-26, ARR | -0.199727 | -0.199727 | yes |
| Forecast Versions | Error chart value (Naive), FC Jul-26, ARR | 0.04802 | 0.04802 | yes |
| Forecast Versions | Error chart value (Statistical), FC Jul-26, ARR | 0.002564 | 0.002564 | yes |
| Forecast Versions | Error chart value (Published), FC Jul-26, ARR | 0.004561 | 0.004561 | yes |
| Forecast Versions | WAPE naive, FC Aug-26, Revenue | 0.048137 | 0.048137 | yes |
| Forecast Versions | WAPE statistical, FC Aug-26, Revenue | 0.003994 | 0.003994 | yes |
| Forecast Versions | WAPE published, FC Aug-26, Revenue | 0.022653 | 0.022653 | yes |
| Forecast Versions | Value added (pp), FC Aug-26, Revenue | -1.865891 | -1.865891 | yes |
| Forecast Versions | Error chart value (Naive), FC Aug-26, Revenue | 0.048137 | 0.048137 | yes |
| Forecast Versions | Error chart value (Statistical), FC Aug-26, Revenue | 0.003994 | 0.003994 | yes |
| Forecast Versions | Error chart value (Published), FC Aug-26, Revenue | 0.022653 | 0.022653 | yes |
| Forecast Versions | WAPE naive, FC Aug-26, EBITDA | 0.176256 | 0.176256 | yes |
| Forecast Versions | WAPE statistical, FC Aug-26, EBITDA | 0.131803 | 0.131803 | yes |
| Forecast Versions | WAPE published, FC Aug-26, EBITDA | 0.17801 | 0.17801 | yes |
| Forecast Versions | Value added (pp), FC Aug-26, EBITDA | -4.620666 | -4.620666 | yes |
| Forecast Versions | Error chart value (Naive), FC Aug-26, EBITDA | 0.176256 | 0.176256 | yes |
| Forecast Versions | Error chart value (Statistical), FC Aug-26, EBITDA | 0.131803 | 0.131803 | yes |
| Forecast Versions | Error chart value (Published), FC Aug-26, EBITDA | 0.17801 | 0.17801 | yes |
| Forecast Versions | WAPE naive, FC Aug-26, ARR | 0.044534 | 0.044534 | yes |
| Forecast Versions | WAPE statistical, FC Aug-26, ARR | 0.008356 | 0.008356 | yes |
| Forecast Versions | WAPE published, FC Aug-26, ARR | 0.005491 | 0.005491 | yes |
| Forecast Versions | Value added (pp), FC Aug-26, ARR | 0.286596 | 0.286596 | yes |
| Forecast Versions | Error chart value (Naive), FC Aug-26, ARR | 0.044534 | 0.044534 | yes |
| Forecast Versions | Error chart value (Statistical), FC Aug-26, ARR | 0.008356 | 0.008356 | yes |
| Forecast Versions | Error chart value (Published), FC Aug-26, ARR | 0.005491 | 0.005491 | yes |
| Forecast Versions | WAPE naive, FC Sep-26, Revenue | 0.051433 | 0.051433 | yes |
| Forecast Versions | WAPE statistical, FC Sep-26, Revenue | 0.004189 | 0.004189 | yes |
| Forecast Versions | WAPE published, FC Sep-26, Revenue | 0.019925 | 0.019925 | yes |
| Forecast Versions | Value added (pp), FC Sep-26, Revenue | -1.573586 | -1.573586 | yes |
| Forecast Versions | Error chart value (Naive), FC Sep-26, Revenue | 0.051433 | 0.051433 | yes |
| Forecast Versions | Error chart value (Statistical), FC Sep-26, Revenue | 0.004189 | 0.004189 | yes |
| Forecast Versions | Error chart value (Published), FC Sep-26, Revenue | 0.019925 | 0.019925 | yes |
| Forecast Versions | WAPE naive, FC Sep-26, EBITDA | 0.175361 | 0.175361 | yes |
| Forecast Versions | WAPE statistical, FC Sep-26, EBITDA | 0.179718 | 0.179718 | yes |
| Forecast Versions | WAPE published, FC Sep-26, EBITDA | 0.143325 | 0.143325 | yes |
| Forecast Versions | Value added (pp), FC Sep-26, EBITDA | 3.639265 | 3.639265 | yes |
| Forecast Versions | Error chart value (Naive), FC Sep-26, EBITDA | 0.175361 | 0.175361 | yes |
| Forecast Versions | Error chart value (Statistical), FC Sep-26, EBITDA | 0.179718 | 0.179718 | yes |
| Forecast Versions | Error chart value (Published), FC Sep-26, EBITDA | 0.143325 | 0.143325 | yes |
| Forecast Versions | WAPE naive, FC Sep-26, ARR | 0.036827 | 0.036827 | yes |
| Forecast Versions | WAPE statistical, FC Sep-26, ARR | 0.007056 | 0.007056 | yes |
| Forecast Versions | WAPE published, FC Sep-26, ARR | 0.002146 | 0.002146 | yes |
| Forecast Versions | Value added (pp), FC Sep-26, ARR | 0.491016 | 0.491016 | yes |
| Forecast Versions | Error chart value (Naive), FC Sep-26, ARR | 0.036827 | 0.036827 | yes |
| Forecast Versions | Error chart value (Statistical), FC Sep-26, ARR | 0.007056 | 0.007056 | yes |
| Forecast Versions | Error chart value (Published), FC Sep-26, ARR | 0.002146 | 0.002146 | yes |
| Forecast Versions | WAPE naive, FC Oct-26, Revenue | 0.026782 | 0.026782 | yes |
| Forecast Versions | WAPE statistical, FC Oct-26, Revenue | 0.003924 | 0.003924 | yes |
| Forecast Versions | WAPE published, FC Oct-26, Revenue | 0.019449 | 0.019449 | yes |
| Forecast Versions | Value added (pp), FC Oct-26, Revenue | -1.552503 | -1.552503 | yes |
| Forecast Versions | Error chart value (Naive), FC Oct-26, Revenue | 0.026782 | 0.026782 | yes |
| Forecast Versions | Error chart value (Statistical), FC Oct-26, Revenue | 0.003924 | 0.003924 | yes |
| Forecast Versions | Error chart value (Published), FC Oct-26, Revenue | 0.019449 | 0.019449 | yes |
| Forecast Versions | WAPE naive, FC Oct-26, EBITDA | 0.376674 | 0.376674 | yes |
| Forecast Versions | WAPE statistical, FC Oct-26, EBITDA | 0.194772 | 0.194772 | yes |
| Forecast Versions | WAPE published, FC Oct-26, EBITDA | 0.072041 | 0.072041 | yes |
| Forecast Versions | Value added (pp), FC Oct-26, EBITDA | 12.273099 | 12.273099 | yes |
| Forecast Versions | Error chart value (Naive), FC Oct-26, EBITDA | 0.376674 | 0.376674 | yes |
| Forecast Versions | Error chart value (Statistical), FC Oct-26, EBITDA | 0.194772 | 0.194772 | yes |
| Forecast Versions | Error chart value (Published), FC Oct-26, EBITDA | 0.072041 | 0.072041 | yes |
| Forecast Versions | WAPE naive, FC Oct-26, ARR | 0.01949 | 0.01949 | yes |
| Forecast Versions | WAPE statistical, FC Oct-26, ARR | 0.004553 | 0.004553 | yes |
| Forecast Versions | WAPE published, FC Oct-26, ARR | 0.001947 | 0.001947 | yes |
| Forecast Versions | Value added (pp), FC Oct-26, ARR | 0.26065 | 0.26065 | yes |
| Forecast Versions | Error chart value (Naive), FC Oct-26, ARR | 0.01949 | 0.01949 | yes |
| Forecast Versions | Error chart value (Statistical), FC Oct-26, ARR | 0.004553 | 0.004553 | yes |
| Forecast Versions | Error chart value (Published), FC Oct-26, ARR | 0.001947 | 0.001947 | yes |
| Forecast Versions | WAPE naive, FC Nov-26, Revenue | 0.017025 | 0.017025 | yes |
| Forecast Versions | WAPE statistical, FC Nov-26, Revenue | 0.00703 | 0.00703 | yes |
| Forecast Versions | WAPE published, FC Nov-26, Revenue | 0.025715 | 0.025715 | yes |
| Forecast Versions | Value added (pp), FC Nov-26, Revenue | -1.868595 | -1.868595 | yes |
| Forecast Versions | Error chart value (Naive), FC Nov-26, Revenue | 0.017025 | 0.017025 | yes |
| Forecast Versions | Error chart value (Statistical), FC Nov-26, Revenue | 0.00703 | 0.00703 | yes |
| Forecast Versions | Error chart value (Published), FC Nov-26, Revenue | 0.025715 | 0.025715 | yes |
| Forecast Versions | WAPE naive, FC Nov-26, EBITDA | 0.12365 | 0.12365 | yes |
| Forecast Versions | WAPE statistical, FC Nov-26, EBITDA | 0.147891 | 0.147891 | yes |
| Forecast Versions | WAPE published, FC Nov-26, EBITDA | 0.022124 | 0.022124 | yes |
| Forecast Versions | Value added (pp), FC Nov-26, EBITDA | 12.576694 | 12.576694 | yes |
| Forecast Versions | Error chart value (Naive), FC Nov-26, EBITDA | 0.12365 | 0.12365 | yes |
| Forecast Versions | Error chart value (Statistical), FC Nov-26, EBITDA | 0.147891 | 0.147891 | yes |
| Forecast Versions | Error chart value (Published), FC Nov-26, EBITDA | 0.022124 | 0.022124 | yes |
| Forecast Versions | WAPE naive, FC Nov-26, ARR | 0.017417 | 0.017417 | yes |
| Forecast Versions | WAPE statistical, FC Nov-26, ARR | 0.001591 | 0.001591 | yes |
| Forecast Versions | WAPE published, FC Nov-26, ARR | 0.00385 | 0.00385 | yes |
| Forecast Versions | Value added (pp), FC Nov-26, ARR | -0.225863 | -0.225863 | yes |
| Forecast Versions | Error chart value (Naive), FC Nov-26, ARR | 0.017417 | 0.017417 | yes |
| Forecast Versions | Error chart value (Statistical), FC Nov-26, ARR | 0.001591 | 0.001591 | yes |
| Forecast Versions | Error chart value (Published), FC Nov-26, ARR | 0.00385 | 0.00385 | yes |
| Forecast Versions | Accuracy subtitle, metric = EBITDA | Metric: EBITDA • strong bar = chosen version | Metric: EBITDA • strong bar = chosen version | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Jul-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Jul-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Aug-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Aug-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Sep-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Sep-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Oct-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Oct-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Nov-26 is the strong bar | #1E4E8C | #1E4E8C | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Nov-26 prints its numbers (label colour) | #1D2939 | #1D2939 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Dec-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with nothing chosen (newest version with scored months): FC Dec-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Jul-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Jul-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Aug-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Aug-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Sep-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Sep-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Oct-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Oct-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Nov-26 is the strong bar | #1E4E8C | #1E4E8C | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Nov-26 prints its numbers (label colour) | #1D2939 | #1D2939 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Dec-26 is the strong bar | #C3CFE2 | #C3CFE2 | yes |
| Forecast Versions | Highlight with FC Nov-26 chosen: FC Dec-26 prints its numbers (label colour) | #FFFFFF | #FFFFFF | yes |
| Full-Year Outlook | Source FC Dec-26: revenue outlook (tile) | 34,592,506.54 | 34,592,506.54 | yes |
| Full-Year Outlook | Source FC Dec-26: EBITDA outlook (tile) | 4,466,017.20 | 4,466,017.20 | yes |
| Full-Year Outlook | Source FC Dec-26: ARR at year end (tile) | 33,870,194.35 | 33,870,194.35 | yes |
| Full-Year Outlook | Source FC Dec-26: cash at year end (tile) | 23,792,756.93 | 23,792,756.93 | yes |
| Full-Year Outlook | Source FC Dec-26: revenue gap to budget | -2,320,879.69 | -2,320,879.69 | yes |
| Full-Year Outlook | Source FC Dec-26: revenue gap % | -0.062874 | -0.062874 | yes |
| Full-Year Outlook | Source FC Dec-26: EBITDA gap % | -0.125181 | -0.125181 | yes |
| Full-Year Outlook | Source FC Dec-26: ARR gap % | -0.088383 | -0.088383 | yes |
| Full-Year Outlook | Source FC Dec-26: cash gap % | -0.101543 | -0.101543 | yes |
| Full-Year Outlook | Source FC Dec-26: revenue vs prior year % | 0.202488 | 0.202488 | yes |
| Full-Year Outlook | Source FC Dec-26: remaining forecast revenue (table) | 29,183,519.55 | 29,183,519.55 | yes |
| Full-Year Outlook | Source FC Dec-26: ARR outlook check (bridge closes, must be 0) | -0 | 0 | yes |
| Full-Year Outlook | Source FC Nov-26: revenue outlook (tile) | 34,470,591.16 | 34,470,591.16 | yes |
| Full-Year Outlook | Source FC Nov-26: EBITDA outlook (tile) | 4,776,159.38 | 4,776,159.38 | yes |
| Full-Year Outlook | Source FC Nov-26: ARR at year end (tile) | 33,825,766.93 | 33,825,766.93 | yes |
| Full-Year Outlook | Source FC Nov-26: cash at year end (tile) | 24,063,934.04 | 24,063,934.04 | yes |
| Full-Year Outlook | Source FC Nov-26: revenue gap to budget | -2,442,795.07 | -2,442,795.07 | yes |
| Full-Year Outlook | Source FC Nov-26: revenue gap % | -0.066176 | -0.066176 | yes |
| Full-Year Outlook | Source FC Nov-26: EBITDA gap % | -0.064429 | -0.064429 | yes |
| Full-Year Outlook | Source FC Nov-26: ARR gap % | -0.089578 | -0.089578 | yes |
| Full-Year Outlook | Source FC Nov-26: cash gap % | -0.091302 | -0.091302 | yes |
| Full-Year Outlook | Source FC Nov-26: revenue vs prior year % | 0.19825 | 0.19825 | yes |
| Full-Year Outlook | Source FC Nov-26: remaining forecast revenue (table) | 29,061,604.17 | 29,061,604.17 | yes |
| Full-Year Outlook | Source FC Nov-26: ARR outlook check (bridge closes, must be 0) | 0 | 0 | yes |
| Full-Year Outlook | Source FC Oct-26: revenue outlook (tile) | 34,567,235.23 | 34,567,235.23 | yes |
| Full-Year Outlook | Source FC Oct-26: EBITDA outlook (tile) | 4,886,567.87 | 4,886,567.87 | yes |
| Full-Year Outlook | Source FC Oct-26: ARR at year end (tile) | 33,836,196.41 | 33,836,196.41 | yes |
| Full-Year Outlook | Source FC Oct-26: cash at year end (tile) | 24,170,299.24 | 24,170,299.24 | yes |
| Full-Year Outlook | Source FC Oct-26: revenue gap to budget | -2,346,151.00 | -2,346,151.00 | yes |
| Full-Year Outlook | Source FC Oct-26: revenue gap % | -0.063558 | -0.063558 | yes |
| Full-Year Outlook | Source FC Oct-26: EBITDA gap % | -0.042802 | -0.042802 | yes |
| Full-Year Outlook | Source FC Oct-26: ARR gap % | -0.089298 | -0.089298 | yes |
| Full-Year Outlook | Source FC Oct-26: cash gap % | -0.087286 | -0.087286 | yes |
| Full-Year Outlook | Source FC Oct-26: revenue vs prior year % | 0.20161 | 0.20161 | yes |
| Full-Year Outlook | Source FC Oct-26: remaining forecast revenue (table) | 29,158,248.24 | 29,158,248.24 | yes |
| Full-Year Outlook | Source FC Oct-26: ARR outlook check (bridge closes, must be 0) | 0 | 0 | yes |
| Full-Year Outlook | Source System Base: revenue outlook (tile) | 35,329,008.46 | 35,329,008.46 | yes |
| Full-Year Outlook | Source System Base: EBITDA outlook (tile) | 3,854,963.18 | 3,854,963.18 | yes |
| Full-Year Outlook | Source System Base: ARR at year end (tile) | 34,833,770.00 | 34,833,770.00 | yes |
| Full-Year Outlook | Source System Base: cash at year end (tile) | 23,426,315.57 | 23,426,315.57 | yes |
| Full-Year Outlook | Source System Base: revenue gap to budget | -1,584,377.77 | -1,584,377.77 | yes |
| Full-Year Outlook | Source System Base: revenue gap % | -0.042921 | -0.042921 | yes |
| Full-Year Outlook | Source System Base: EBITDA gap % | -0.244876 | -0.244876 | yes |
| Full-Year Outlook | Source System Base: ARR gap % | -0.062448 | -0.062448 | yes |
| Full-Year Outlook | Source System Base: cash gap % | -0.11538 | -0.11538 | yes |
| Full-Year Outlook | Source System Base: revenue vs prior year % | 0.22809 | 0.22809 | yes |
| Full-Year Outlook | Source System Base: remaining forecast revenue (table) | 29,920,021.47 | 29,920,021.47 | yes |
| Full-Year Outlook | Source System Base: ARR outlook check (bridge closes, must be 0) | 0 | 0 | yes |
| Full-Year Outlook | Revenue budget, full year | 36,913,386.23 | 36,913,386.23 | yes |
| Full-Year Outlook | Revenue actual year to date (table) | 5,408,986.99 | 5,408,986.99 | yes |
| Full-Year Outlook | Revenue prior fiscal year | 28,767,434.86 | 28,767,434.86 | yes |
| Full-Year Outlook | EBITDA prior fiscal year (budget FY EBITDA) | 5,105,074.74 | 5,105,074.74 | yes |
| Full-Year Outlook | ARR budget at year end | 37,153,958.00 | 37,153,958.00 | yes |
| Full-Year Outlook | ARR prior fiscal year end | 28,144,172.00 | 28,144,172.00 | yes |
| Full-Year Outlook | Cash prior fiscal year end | 19,085,104.71 | 19,085,104.71 | yes |
| Full-Year Outlook | Default source name | ★ FC Dec-26 (latest official) | ★ FC Dec-26 (latest official) | yes |
| Full-Year Outlook | Source note months remaining | ★ FC Dec-26 (latest official) supplies the forecast for the 10 remaining month(s) of the fiscal year. System Base is shown as a reference. | ★ FC Dec-26 (latest official) supplies the forecast for the 10 remaining month(s) of the fiscal year. System Base is shown as a reference. | yes |
| Full-Year Outlook | Evolution bar FC Oct-26 (as published) | 34,462,034.14 | 34,462,034.14 | yes |
| Full-Year Outlook | Evolution bar FC Nov-26 (as published) | 34,400,446.69 | 34,400,446.69 | yes |
| Full-Year Outlook | Evolution bar FC Dec-26 (as published) | 34,592,506.54 | 34,592,506.54 | yes |
| Full-Year Outlook | Evolution bar System Base today (gold reference) | 35,329,008.46 | 35,329,008.46 | yes |
| Full-Year Outlook | Evolution bar FY budget | 36,913,386.23 | 36,913,386.23 | yes |
| Full-Year Outlook | EBITDA bridge step: Revenue | -2,320,879.69 | -2,320,879.69 | yes |
| Full-Year Outlook | EBITDA bridge step: COGS | 463,527.05 | 463,527.05 | yes |
| Full-Year Outlook | EBITDA bridge step: Sales & Marketing | 563,807.90 | 563,807.90 | yes |
| Full-Year Outlook | EBITDA bridge step: R&D | 522,707.41 | 522,707.41 | yes |
| Full-Year Outlook | EBITDA bridge step: G&A | 131,779.79 | 131,779.79 | yes |
| Full-Year Outlook | EBITDA bridge: budget EBITDA bar | 5,105,074.74 | 5,105,074.74 | yes |
| Full-Year Outlook | EBITDA bridge: outlook EBITDA bar | 4,466,017.20 | 4,466,017.20 | yes |
| Full-Year Outlook | EBITDA bridge: check (must be 0) | -0 | 0 | yes |
| Full-Year Outlook | Largest variances: Subscription Revenue (favourable positive) | -1,993,317.86 | -1,993,317.86 | yes |
| Full-Year Outlook | Largest variances: R&D Payroll (favourable positive) | 491,593.89 | 491,593.89 | yes |
| Full-Year Outlook | Largest variances: Professional Services Revenue (favourable positive) | -311,565.88 | -311,565.88 | yes |
| Outlook Drivers | Revenue gap by region: EMEA | -925,501.29 | -925,501.29 | yes |
| Outlook Drivers | Revenue gap % by region: EMEA | -0.062527 | -0.062527 | yes |
| Outlook Drivers | Revenue gap by region: North America | -750,657.38 | -750,657.38 | yes |
| Outlook Drivers | Revenue gap % by region: North America | -0.055052 | -0.055052 | yes |
| Outlook Drivers | Revenue gap by region: APAC | -332,299.56 | -332,299.56 | yes |
| Outlook Drivers | Revenue gap % by region: APAC | -0.054496 | -0.054496 | yes |
| Outlook Drivers | Revenue gap by region: LATAM | -312,421.46 | -312,421.46 | yes |
| Outlook Drivers | Revenue gap % by region: LATAM | -0.131339 | -0.131339 | yes |
| Outlook Drivers | Revenue gap by product: Core Platform | -898,900.12 | -898,900.12 | yes |
| Outlook Drivers | Revenue gap % by product: Core Platform | -0.049465 | -0.049465 | yes |
| Outlook Drivers | Revenue gap by product: Analytics Suite | -720,987.92 | -720,987.92 | yes |
| Outlook Drivers | Revenue gap % by product: Analytics Suite | -0.061422 | -0.061422 | yes |
| Outlook Drivers | Revenue gap by product: Automation Add-ons | -700,991.65 | -700,991.65 | yes |
| Outlook Drivers | Revenue gap % by product: Automation Add-ons | -0.100103 | -0.100103 | yes |
| Outlook Drivers | Gap by month: cumulative revenue gap at the fiscal year end | -2,320,879.69 | -2,320,879.69 | yes |
| Outlook Drivers | Monthly phasing, revenue, Nov 2026 (actual column) | 2,727,712.59 | 2,727,712.59 | yes |
| Outlook Drivers | Monthly phasing, revenue, Dec 2026 (forecast column) | 2,694,716.30 | 2,694,716.30 | yes |
| Outlook Drivers | Monthly phasing, revenue, Sep 2027 (forecast column) | 3,133,571.72 | 3,133,571.72 | yes |
| Outlook Drivers | Monthly phasing, ARR, Sep 2027 (forecast column starts from the actual position) | 33,870,194.35 | 33,870,194.35 | yes |
| Outlook Drivers | Monthly phasing, ARR, Dec 2026 | 29,567,996.43 | 29,567,996.43 | yes |
| Outlook Drivers | Monthly phasing, Cash, Sep 2027 (forecast column starts from the actual position) | 23,792,756.93 | 23,792,756.93 | yes |
| Outlook Drivers | Monthly phasing, Cash, Dec 2026 | 20,062,454.30 | 20,062,454.30 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: step Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: running total after Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: step New business | -1,490,551.10 | -1,490,551.10 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: running total after New business | -2,301,378.10 | -2,301,378.10 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: step Expansion | -941,783.52 | -941,783.52 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: running total after Expansion | -3,243,161.62 | -3,243,161.62 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: step Contraction | 21,040.89 | 21,040.89 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: running total after Contraction | -3,222,120.73 | -3,222,120.73 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: step Churn | -61,642.92 | -61,642.92 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: running total after Churn | -3,283,763.65 | -3,283,763.65 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: total ARR gap bar | -3,283,763.65 | -3,283,763.65 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | ARR gap bridge, FC Dec-26: sum of the five steps equals the independent total | -3,283,763.65 | -3,283,763.65 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: step Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: running total after Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: step New business | -1,517,243.84 | -1,517,243.84 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: running total after New business | -2,328,070.84 | -2,328,070.84 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: step Expansion | -948,288.55 | -948,288.55 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: running total after Expansion | -3,276,359.39 | -3,276,359.39 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: step Contraction | 21,049.12 | 21,049.12 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: running total after Contraction | -3,255,310.27 | -3,255,310.27 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: step Churn | -72,880.80 | -72,880.80 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: running total after Churn | -3,328,191.07 | -3,328,191.07 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: total ARR gap bar | -3,328,191.07 | -3,328,191.07 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: steps add up to the total (check, must be 0) | 0 | 0 | yes |
| Outlook Drivers | ARR gap bridge, FC Nov-26: sum of the five steps equals the independent total | -3,328,191.07 | -3,328,191.07 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: step Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: running total after Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: step New business | -1,481,911.08 | -1,481,911.08 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: running total after New business | -2,292,738.08 | -2,292,738.08 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: step Expansion | -946,027.23 | -946,027.23 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: running total after Expansion | -3,238,765.31 | -3,238,765.31 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: step Contraction | 15,208.95 | 15,208.95 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: running total after Contraction | -3,223,556.36 | -3,223,556.36 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: step Churn | -94,205.23 | -94,205.23 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: running total after Churn | -3,317,761.59 | -3,317,761.59 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: total ARR gap bar | -3,317,761.59 | -3,317,761.59 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | ARR gap bridge, FC Oct-26: sum of the five steps equals the independent total | -3,317,761.59 | -3,317,761.59 | yes |
| Outlook Drivers | ARR gap bridge, System Base: step Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: running total after Opening gap | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: step New business | -784,511.00 | -784,511.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: running total after New business | -1,595,338.00 | -1,595,338.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: step Expansion | -824,318.00 | -824,318.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: running total after Expansion | -2,419,656.00 | -2,419,656.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: step Contraction | 27,601.00 | 27,601.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: running total after Contraction | -2,392,055.00 | -2,392,055.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: step Churn | 71,867.00 | 71,867.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: running total after Churn | -2,320,188.00 | -2,320,188.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: total ARR gap bar | -2,320,188.00 | -2,320,188.00 | yes |
| Outlook Drivers | ARR gap bridge, System Base: steps add up to the total (check, must be 0) | 0 | 0 | yes |
| Outlook Drivers | ARR gap bridge, System Base: sum of the five steps equals the independent total | -2,320,188.00 | -2,320,188.00 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Opening gap: top of the bar | 0 | 0 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Opening gap: invisible base | 0 | 0 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Opening gap: visible bar (red) | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | Bridge bar geometry (default source), New business: top of the bar | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | Bridge bar geometry (default source), New business: invisible base | -810,827.00 | -810,827.00 | yes |
| Outlook Drivers | Bridge bar geometry (default source), New business: visible bar (red) | -1,490,551.10 | -1,490,551.10 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Expansion: top of the bar | -2,301,378.10 | -2,301,378.10 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Expansion: invisible base | -2,301,378.10 | -2,301,378.10 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Expansion: visible bar (red) | -941,783.52 | -941,783.52 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Contraction: top of the bar | -3,222,120.73 | -3,222,120.73 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Contraction: invisible base | -3,222,120.73 | -3,222,120.73 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Contraction: visible bar (green) | -21,040.89 | -21,040.89 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Churn: top of the bar | -3,222,120.73 | -3,222,120.73 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Churn: invisible base | -3,222,120.73 | -3,222,120.73 | yes |
| Outlook Drivers | Bridge bar geometry (default source), Churn: visible bar (red) | -61,642.92 | -61,642.92 | yes |
| Outlook Drivers | ARR bridge subtitle (says the outlook starts from the last actual) | ARR only • EUR k • step = outlook movement minus budget movement • red = worse than budget • outlook starts from the Nov 2026 actual | ARR only • EUR k • step = outlook movement minus budget movement • red = worse than budget • outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Gap by month legend names stay short (Above/Below/Cumulative): measure still returns the gap | -139,917.05 | -139,917.05 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step EBITDA | -639,057.54 | -639,057.54 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after EBITDA | -2,316,188.61 | -2,316,188.61 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step Taxes | 63,905.75 | 63,905.75 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after Taxes | -2,252,282.86 | -2,252,282.86 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step Interest | -52,756.59 | -52,756.59 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after Interest | -2,305,039.45 | -2,305,039.45 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step Working capital | -394,036.59 | -394,036.59 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after Working capital | -2,699,076.04 | -2,699,076.04 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: step Capex | 10,048.52 | 10,048.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after Capex | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: total cash gap bar | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: the six steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: running total after the six steps equals the independent closing gap | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Dec-26: closing cash gap = outlook closing cash minus budget closing cash (tile logic) | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step EBITDA | -328,915.36 | -328,915.36 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after EBITDA | -2,006,046.43 | -2,006,046.43 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step Taxes | 32,891.54 | 32,891.54 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after Taxes | -1,973,154.89 | -1,973,154.89 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step Interest | -50,095.37 | -50,095.37 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after Interest | -2,023,250.26 | -2,023,250.26 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step Working capital | -400,700.70 | -400,700.70 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after Working capital | -2,423,950.96 | -2,423,950.96 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: step Capex | 6,100.55 | 6,100.55 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after Capex | -2,417,850.41 | -2,417,850.41 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: total cash gap bar | -2,417,850.41 | -2,417,850.41 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: the six steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: running total after the six steps equals the independent closing gap | -2,417,850.41 | -2,417,850.41 | yes |
| Outlook Drivers | Cash gap bridge, FC Nov-26: closing cash gap = outlook closing cash minus budget closing cash (tile logic) | -2,417,850.41 | -2,417,850.41 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step EBITDA | -218,506.87 | -218,506.87 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after EBITDA | -1,895,637.94 | -1,895,637.94 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step Taxes | 21,850.69 | 21,850.69 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after Taxes | -1,873,787.25 | -1,873,787.25 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step Interest | -49,066.20 | -49,066.20 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after Interest | -1,922,853.45 | -1,922,853.45 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step Working capital | -399,136.28 | -399,136.28 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after Working capital | -2,321,989.73 | -2,321,989.73 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: step Capex | 10,504.52 | 10,504.52 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after Capex | -2,311,485.21 | -2,311,485.21 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: total cash gap bar | -2,311,485.21 | -2,311,485.21 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: the six steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: running total after the six steps equals the independent closing gap | -2,311,485.21 | -2,311,485.21 | yes |
| Outlook Drivers | Cash gap bridge, FC Oct-26: closing cash gap = outlook closing cash minus budget closing cash (tile logic) | -2,311,485.21 | -2,311,485.21 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after Opening gap | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step EBITDA | -1,250,111.56 | -1,250,111.56 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after EBITDA | -2,927,242.63 | -2,927,242.63 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step Taxes | 125,011.16 | 125,011.16 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after Taxes | -2,802,231.47 | -2,802,231.47 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step Interest | -52,900.62 | -52,900.62 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after Interest | -2,855,132.09 | -2,855,132.09 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step Working capital | -228,354.31 | -228,354.31 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after Working capital | -3,083,486.40 | -3,083,486.40 | yes |
| Outlook Drivers | Cash gap bridge, System Base: step Capex | 28,017.52 | 28,017.52 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after Capex | -3,055,468.88 | -3,055,468.88 | yes |
| Outlook Drivers | Cash gap bridge, System Base: total cash gap bar | -3,055,468.88 | -3,055,468.88 | yes |
| Outlook Drivers | Cash gap bridge, System Base: the six steps add up to the total (check, must be 0) | -0 | 0 | yes |
| Outlook Drivers | Cash gap bridge, System Base: running total after the six steps equals the independent closing gap | -3,055,468.88 | -3,055,468.88 | yes |
| Outlook Drivers | Cash gap bridge, System Base: closing cash gap = outlook closing cash minus budget closing cash (tile logic) | -3,055,468.88 | -3,055,468.88 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Opening gap: top of the bar | 0 | 0 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Opening gap: invisible base | 0 | 0 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Opening gap: visible bar (red) | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), EBITDA: top of the bar | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), EBITDA: invisible base | -1,677,131.07 | -1,677,131.07 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), EBITDA: visible bar (red) | -639,057.54 | -639,057.54 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Taxes: top of the bar | -2,252,282.86 | -2,252,282.86 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Taxes: invisible base | -2,252,282.86 | -2,252,282.86 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Taxes: visible bar (green) | -63,905.75 | -63,905.75 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Interest: top of the bar | -2,252,282.86 | -2,252,282.86 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Interest: invisible base | -2,252,282.86 | -2,252,282.86 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Interest: visible bar (red) | -52,756.59 | -52,756.59 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Working capital: top of the bar | -2,305,039.45 | -2,305,039.45 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Working capital: invisible base | -2,305,039.45 | -2,305,039.45 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Working capital: visible bar (red) | -394,036.59 | -394,036.59 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Capex: top of the bar | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Capex: invisible base | -2,689,027.52 | -2,689,027.52 | yes |
| Outlook Drivers | Cash bridge bar geometry (default source), Capex: visible bar (green) | -10,048.52 | -10,048.52 | yes |
| Outlook Drivers | Cash bridge subtitle (says the outlook starts from the last actual) | Cash only • EUR k • step = outlook flow minus budget flow • red = worse than budget • outlook starts from the Nov 2026 actual | Cash only • EUR k • step = outlook flow minus budget flow • red = worse than budget • outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Gap-by-month subtitle with ARR | Month-end balance vs budget, EUR k • green above, red below • no running total • outlook starts from the Nov 2026 actual | Month-end balance vs budget, EUR k • green above, red below • no running total • outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Gap-by-month subtitle with Revenue | Columns: gap of the month, EUR k, green = above budget, red = below • line: cumulative gap (right axis) | Columns: gap of the month, EUR k, green = above budget, red = below • line: cumulative gap (right axis) | yes |
| Outlook Drivers | Rebase note | outlook starts from the Nov 2026 actual | outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Phasing subtitle with ARR (says the outlook starts from the last actual) | Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above • outlook starts from the Nov 2026 actual | Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above • outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Phasing subtitle with Revenue (no rebase note, revenue is not rebased) | Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above | Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above | yes |
| Outlook Drivers | Region and product gap subtitle with ARR | Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below • outlook starts from the Nov 2026 actual | Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below • outlook starts from the Nov 2026 actual | yes |
| Outlook Drivers | Region and product gap subtitle with Revenue | Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below | Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below | yes |
| Outlook Drivers | Region and product gap subtitle with Cash | Cash is held at company level: no split by region or product | Cash is held at company level: no split by region or product | yes |
| Full-Year Outlook | Line under the four tiles | Revenue and EBITDA = actuals to date + the source's forecast for the remaining months • ARR and cash = the actual position of Nov 2026 + the source's forecast movements | Revenue and EBITDA = actuals to date + the source's forecast for the remaining months • ARR and cash = the actual position of Nov 2026 + the source's forecast movements | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202410 | 1,656,887.08 | 1,656,887.08 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202411 | 1,674,336.59 | 1,674,336.59 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202412 | 1,750,982.57 | 1,750,982.57 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202501 | 1,717,848.90 | 1,717,848.90 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202502 | 1,779,288.95 | 1,779,288.95 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202503 | 1,869,302.99 | 1,869,302.99 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202504 | 1,830,142.12 | 1,830,142.12 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202505 | 1,823,217.31 | 1,823,217.31 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202506 | 1,905,591.46 | 1,905,591.46 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202507 | 1,867,063.36 | 1,867,063.36 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202508 | 1,844,133.28 | 1,844,133.28 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202509 | 2,007,834.40 | 2,007,834.40 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202510 | 1,995,559.99 | 1,995,559.99 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202511 | 2,025,607.28 | 2,025,607.28 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202512 | 2,141,727.12 | 2,141,727.12 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202601 | 2,084,849.41 | 2,084,849.41 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202602 | 2,170,299.15 | 2,170,299.15 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202603 | 2,274,402.00 | 2,274,402.00 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202604 | 2,179,511.05 | 2,179,511.05 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202605 | 2,259,519.02 | 2,259,519.02 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202606 | 2,259,970.28 | 2,259,970.28 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202607 | 2,231,957.26 | 2,231,957.26 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202608 | 2,218,569.04 | 2,218,569.04 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202609 | 2,423,242.67 | 2,423,242.67 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202610 | 2,326,759.20 | 2,326,759.20 | yes |
| P&L Analysis | Cost structure, monthly total, nothing chosen (full history) (month / total costs) · 202611 | 2,412,209.24 | 2,412,209.24 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202410 | 0.760503, 0.769849, 0.080756, 0.092316 | 0.760503, 0.769849, 0.080756, 0.092316 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202411 | 0.765573, 0.768211, 0.081275, 0.089433 | 0.765573, 0.768211, 0.081275, 0.089433 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202412 | 0.765134, 0.767757, 0.044303, 0.062687 | 0.765134, 0.767757, 0.044303, 0.062687 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202501 | 0.754694, 0.763904, 0.074036, 0.096107 | 0.754694, 0.763904, 0.074036, 0.096107 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202502 | 0.758839, 0.76348, 0.062329, 0.067083 | 0.758839, 0.76348, 0.062329, 0.067083 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202503 | 0.759673, 0.766961, 0.040197, 0.060385 | 0.759673, 0.766961, 0.040197, 0.060385 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202504 | 0.760876, 0.768294, 0.066327, 0.093177 | 0.760876, 0.768294, 0.066327, 0.093177 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202505 | 0.765692, 0.767356, 0.087451, 0.096617 | 0.765692, 0.767356, 0.087451, 0.096617 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202506 | 0.762729, 0.770129, 0.066535, 0.094402 | 0.762729, 0.770129, 0.066535, 0.094402 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202507 | 0.756782, 0.768287, 0.09429, 0.130756 | 0.756782, 0.768287, 0.09429, 0.130756 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202508 | 0.760318, 0.764823, 0.107265, 0.123303 | 0.760318, 0.764823, 0.107265, 0.123303 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202509 | 0.760278, 0.770538, 0.05954, 0.097828 | 0.760278, 0.770538, 0.05954, 0.097828 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202510 | 0.766681, 0.773382, 0.085124, 0.123515 | 0.766681, 0.773382, 0.085124, 0.123515 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202511 | 0.766617, 0.772268, 0.081289, 0.116813 | 0.766617, 0.772268, 0.081289, 0.116813 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202512 | 0.760929, 0.771917, 0.042248, 0.096575 | 0.760929, 0.771917, 0.042248, 0.096575 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202601 | 0.761067, 0.768421, 0.095453, 0.128952 | 0.761067, 0.768421, 0.095453, 0.128952 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202602 | 0.761589, 0.768437, 0.073939, 0.109157 | 0.761589, 0.768437, 0.073939, 0.109157 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202603 | 0.764916, 0.771756, 0.050972, 0.097295 | 0.764916, 0.771756, 0.050972, 0.097295 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202604 | 0.765689, 0.770268, 0.099517, 0.121414 | 0.765689, 0.770268, 0.099517, 0.121414 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202605 | 0.763222, 0.772564, 0.084178, 0.128434 | 0.763222, 0.772564, 0.084178, 0.128434 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202606 | 0.764956, 0.775213, 0.103012, 0.12643 | 0.764956, 0.775213, 0.103012, 0.12643 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202607 | 0.763622, 0.771071, 0.113782, 0.154948 | 0.763622, 0.771071, 0.113782, 0.154948 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202608 | 0.765772, 0.770881, 0.127403, 0.157554 | 0.765772, 0.770881, 0.127403, 0.157554 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202609 | 0.765914, 0.773635, 0.079337, 0.120004 | 0.765914, 0.773635, 0.079337, 0.120004 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202610 | 0.769725, 0.773074, 0.132219, 0.147564 | 0.769725, 0.773074, 0.132219, 0.147564 | yes |
| P&L Analysis | Margins, nothing chosen (full history) (month / gross margin / budget / EBITDA margin / budget) · 202611 | 0.770217, 0.770551, 0.115666, 0.132618 | 0.770217, 0.770551, 0.115666, 0.132618 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202507 | 1,867,063.36 | 1,867,063.36 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202508 | 1,844,133.28 | 1,844,133.28 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202509 | 2,007,834.40 | 2,007,834.40 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202510 | 1,995,559.99 | 1,995,559.99 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202511 | 2,025,607.28 | 2,025,607.28 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202512 | 2,141,727.12 | 2,141,727.12 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202601 | 2,084,849.41 | 2,084,849.41 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202602 | 2,170,299.15 | 2,170,299.15 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202603 | 2,274,402.00 | 2,274,402.00 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202604 | 2,179,511.05 | 2,179,511.05 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202605 | 2,259,519.02 | 2,259,519.02 | yes |
| P&L Analysis | Cost structure, monthly total, Jun 2026 chosen (month / total costs) · 202606 | 2,259,970.28 | 2,259,970.28 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202507 | 0.756782, 0.768287, 0.09429, 0.130756 | 0.756782, 0.768287, 0.09429, 0.130756 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202508 | 0.760318, 0.764823, 0.107265, 0.123303 | 0.760318, 0.764823, 0.107265, 0.123303 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202509 | 0.760278, 0.770538, 0.05954, 0.097828 | 0.760278, 0.770538, 0.05954, 0.097828 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202510 | 0.766681, 0.773382, 0.085124, 0.123515 | 0.766681, 0.773382, 0.085124, 0.123515 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202511 | 0.766617, 0.772268, 0.081289, 0.116813 | 0.766617, 0.772268, 0.081289, 0.116813 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202512 | 0.760929, 0.771917, 0.042248, 0.096575 | 0.760929, 0.771917, 0.042248, 0.096575 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202601 | 0.761067, 0.768421, 0.095453, 0.128952 | 0.761067, 0.768421, 0.095453, 0.128952 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202602 | 0.761589, 0.768437, 0.073939, 0.109157 | 0.761589, 0.768437, 0.073939, 0.109157 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202603 | 0.764916, 0.771756, 0.050972, 0.097295 | 0.764916, 0.771756, 0.050972, 0.097295 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202604 | 0.765689, 0.770268, 0.099517, 0.121414 | 0.765689, 0.770268, 0.099517, 0.121414 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202605 | 0.763222, 0.772564, 0.084178, 0.128434 | 0.763222, 0.772564, 0.084178, 0.128434 | yes |
| P&L Analysis | Margins, Jun 2026 chosen (month / gross margin / budget / EBITDA margin / budget) · 202606 | 0.764956, 0.775213, 0.103012, 0.12643 | 0.764956, 0.775213, 0.103012, 0.12643 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202410 | 1,656,887.08 | 1,656,887.08 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202411 | 1,674,336.59 | 1,674,336.59 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202412 | 1,750,982.57 | 1,750,982.57 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202501 | 1,717,848.90 | 1,717,848.90 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202502 | 1,779,288.95 | 1,779,288.95 | yes |
| P&L Analysis | Cost structure, monthly total, Mar 2025 chosen (month / total costs) · 202503 | 1,869,302.99 | 1,869,302.99 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202410 | 0.760503, 0.769849, 0.080756, 0.092316 | 0.760503, 0.769849, 0.080756, 0.092316 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202411 | 0.765573, 0.768211, 0.081275, 0.089433 | 0.765573, 0.768211, 0.081275, 0.089433 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202412 | 0.765134, 0.767757, 0.044303, 0.062687 | 0.765134, 0.767757, 0.044303, 0.062687 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202501 | 0.754694, 0.763904, 0.074036, 0.096107 | 0.754694, 0.763904, 0.074036, 0.096107 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202502 | 0.758839, 0.76348, 0.062329, 0.067083 | 0.758839, 0.76348, 0.062329, 0.067083 | yes |
| P&L Analysis | Margins, Mar 2025 chosen (month / gross margin / budget / EBITDA margin / budget) · 202503 | 0.759673, 0.766961, 0.040197, 0.060385 | 0.759673, 0.766961, 0.040197, 0.060385 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202510 | 1,995,559.99 | 1,995,559.99 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202511 | 2,025,607.28 | 2,025,607.28 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202512 | 2,141,727.12 | 2,141,727.12 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202601 | 2,084,849.41 | 2,084,849.41 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202602 | 2,170,299.15 | 2,170,299.15 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202603 | 2,274,402.00 | 2,274,402.00 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202604 | 2,179,511.05 | 2,179,511.05 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202605 | 2,259,519.02 | 2,259,519.02 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202606 | 2,259,970.28 | 2,259,970.28 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202607 | 2,231,957.26 | 2,231,957.26 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202608 | 2,218,569.04 | 2,218,569.04 | yes |
| P&L Analysis | Cost structure, monthly total, FY26 chosen (the months of that fiscal year) (month / total costs) · 202609 | 2,423,242.67 | 2,423,242.67 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202510 | 0.766681, 0.773382, 0.085124, 0.123515 | 0.766681, 0.773382, 0.085124, 0.123515 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202511 | 0.766617, 0.772268, 0.081289, 0.116813 | 0.766617, 0.772268, 0.081289, 0.116813 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202512 | 0.760929, 0.771917, 0.042248, 0.096575 | 0.760929, 0.771917, 0.042248, 0.096575 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202601 | 0.761067, 0.768421, 0.095453, 0.128952 | 0.761067, 0.768421, 0.095453, 0.128952 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202602 | 0.761589, 0.768437, 0.073939, 0.109157 | 0.761589, 0.768437, 0.073939, 0.109157 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202603 | 0.764916, 0.771756, 0.050972, 0.097295 | 0.764916, 0.771756, 0.050972, 0.097295 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202604 | 0.765689, 0.770268, 0.099517, 0.121414 | 0.765689, 0.770268, 0.099517, 0.121414 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202605 | 0.763222, 0.772564, 0.084178, 0.128434 | 0.763222, 0.772564, 0.084178, 0.128434 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202606 | 0.764956, 0.775213, 0.103012, 0.12643 | 0.764956, 0.775213, 0.103012, 0.12643 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202607 | 0.763622, 0.771071, 0.113782, 0.154948 | 0.763622, 0.771071, 0.113782, 0.154948 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202608 | 0.765772, 0.770881, 0.127403, 0.157554 | 0.765772, 0.770881, 0.127403, 0.157554 | yes |
| P&L Analysis | Margins, FY26 chosen (the months of that fiscal year) (month / gross margin / budget / EBITDA margin / budget) · 202609 | 0.765914, 0.773635, 0.079337, 0.120004 | 0.765914, 0.773635, 0.079337, 0.120004 | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202507 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202508 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202509 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202510 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202511 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202512 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202601 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202602 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202603 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202604 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202605 | blank, blank, blank | blank, blank, blank | yes |
| P&L Analysis | Chosen-month marker, Jun 2026 chosen (only that month has a value) · 202606 | 2,259,970.28, 0.764956, 0.103012 | 2,259,970.28, 0.764956, 0.103012 | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202410 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202411 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202412 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202501 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202502 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202503 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202504 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202505 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202506 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202507 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202508 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202509 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202510 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202511 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202512 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202601 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202602 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202603 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202604 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202605 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202606 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202607 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202608 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202609 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202610 | blank | blank | yes |
| P&L Analysis | Chosen-month marker with nothing chosen (no marker) · 202611 | blank | blank | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202512 | 534,611.78 | 534,611.78 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202601 | 550,706.28 | 550,706.28 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202602 | 558,734.68 | 558,734.68 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202603 | 563,392.23 | 563,392.23 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202604 | 567,122.70 | 567,122.70 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202605 | 584,178.70 | 584,178.70 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202606 | 592,196.72 | 592,196.72 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202607 | 595,322.10 | 595,322.10 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202608 | 595,523.27 | 595,523.27 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202609 | 616,128.18 | 616,128.18 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202610 | 617,430.08 | 617,430.08 | yes |
| P&L Analysis | Cost structure, Cost of Goods Sold, Nov 2026 chosen · 202611 | 626,783.08 | 626,783.08 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202512 | 707,213.97 | 707,213.97 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202601 | 617,400.42 | 617,400.42 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202602 | 642,784.02 | 642,784.02 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202603 | 719,099.23 | 719,099.23 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202604 | 657,168.03 | 657,168.03 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202605 | 707,606.64 | 707,606.64 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202606 | 696,595.09 | 696,595.09 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202607 | 661,041.76 | 661,041.76 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202608 | 640,512.22 | 640,512.22 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202609 | 804,825.98 | 804,825.98 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202610 | 719,643.36 | 719,643.36 | yes |
| P&L Analysis | Cost structure, Sales & Marketing, Nov 2026 chosen · 202611 | 760,880.32 | 760,880.32 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202512 | 574,772.55 | 574,772.55 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202601 | 592,706.63 | 592,706.63 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202602 | 603,878.47 | 603,878.47 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202603 | 613,876.15 | 613,876.15 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202604 | 600,960.39 | 600,960.39 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202605 | 623,315.42 | 623,315.42 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202606 | 623,938.03 | 623,938.03 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202607 | 630,054.93 | 630,054.93 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202608 | 637,155.89 | 637,155.89 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202609 | 646,707.19 | 646,707.19 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202610 | 644,914.52 | 644,914.52 | yes |
| P&L Analysis | Cost structure, Research & Development, Nov 2026 chosen · 202611 | 656,001.69 | 656,001.69 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202512 | 325,128.82 | 325,128.82 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202601 | 324,036.08 | 324,036.08 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202602 | 364,901.98 | 364,901.98 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202603 | 378,034.39 | 378,034.39 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202604 | 354,259.93 | 354,259.93 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202605 | 344,418.26 | 344,418.26 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202606 | 347,240.44 | 347,240.44 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202607 | 345,538.47 | 345,538.47 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202608 | 345,377.66 | 345,377.66 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202609 | 355,581.32 | 355,581.32 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202610 | 344,771.24 | 344,771.24 | yes |
| P&L Analysis | Cost structure, General & Administrative, Nov 2026 chosen · 202611 | 368,544.15 | 368,544.15 | yes |
| P&L Analysis | Cost structure subtitle, nothing chosen | Total cost by P&L section, EUR M per month • all months of the selection • not affected by Period basis | Total cost by P&L section, EUR M per month • all months of the selection • not affected by Period basis | yes |
| P&L Analysis | Cost structure subtitle, month chosen | Total cost by P&L section, EUR M per month • 12 months ending Jun 2026 • not affected by Period basis | Total cost by P&L section, EUR M per month • 12 months ending Jun 2026 • not affected by Period basis | yes |
| P&L Analysis | Margin charts subtitle, month chosen | % of revenue • solid = actual, dashed = budget, gold marker = chosen month • 12 months ending Jun 2026 • not affected by Period basis | % of revenue • solid = actual, dashed = budget, gold marker = chosen month • 12 months ending Jun 2026 • not affected by Period basis | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202507 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202508 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202509 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202510 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202511 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202512 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202601 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202602 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202603 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202604 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202605 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | Revenue and EBITDA trend, Jun 2026 chosen: the 12 months ending at it · 202606 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202410 | 1,802,445.75, 1,822,908.42, blank, 145,558.67, 168,284.04, -22,725.37, -0.135042 | 1,802,445.75, 1,822,908.42, blank, 145,558.67, 168,284.04, -22,725.37, -0.135042 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202411 | 1,822,456.09, 1,850,504.20, blank, 148,119.50, 165,496.04, -17,376.54, -0.104997 | 1,822,456.09, 1,850,504.20, blank, 148,119.50, 165,496.04, -17,376.54, -0.104997 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202412 | 1,832,152.26, 1,862,178.25, blank, 81,169.69, 116,734.37, -35,564.68, -0.304663 | 1,832,152.26, 1,862,178.25, blank, 81,169.69, 116,734.37, -35,564.68, -0.304663 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202501 | 1,855,200.61, 1,914,017.26, blank, 137,351.71, 183,951.19, -46,599.48, -0.253325 | 1,855,200.61, 1,914,017.26, blank, 137,351.71, 183,951.19, -46,599.48, -0.253325 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202502 | 1,897,561.97, 1,951,831.89, blank, 118,273.02, 130,934.53, -12,661.51, -0.096701 | 1,897,561.97, 1,951,831.89, blank, 118,273.02, 130,934.53, -12,661.51, -0.096701 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202503 | 1,947,589.78, 1,994,590.45, blank, 78,286.79, 120,444.32, -42,157.53, -0.350017 | 1,947,589.78, 1,994,590.45, blank, 78,286.79, 120,444.32, -42,157.53, -0.350017 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202504 | 1,960,153.04, 2,019,702.66, blank, 130,010.92, 188,190.60, -58,179.68, -0.309153 | 1,960,153.04, 2,019,702.66, blank, 130,010.92, 188,190.60, -58,179.68, -0.309153 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202505 | 1,997,940.01, 2,052,903.40, blank, 174,722.70, 198,344.68, -23,621.98, -0.119096 | 1,997,940.01, 2,052,903.40, blank, 174,722.70, 198,344.68, -23,621.98, -0.119096 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202506 | 2,041,416.39, 2,092,179.59, blank, 135,824.93, 197,505.21, -61,680.28, -0.312297 | 2,041,416.39, 2,092,179.59, blank, 135,824.93, 197,505.21, -61,680.28, -0.312297 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202507 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202508 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202509 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202510 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202511 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202512 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202601 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202602 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202603 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202604 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202605 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202606 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202607 | 2,518,520.63, 2,603,699.02, 2,061,436.55, 286,563.37, 403,438.24, -116,874.87, -0.289697 | 2,518,520.63, 2,603,699.02, 2,061,436.55, 286,563.37, 403,438.24, -116,874.87, -0.289697 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202608 | 2,542,490.86, 2,615,297.38, 2,065,712.90, 323,921.82, 412,049.26, -88,127.44, -0.213876 | 2,542,490.86, 2,615,297.38, 2,065,712.90, 323,921.82, 412,049.26, -88,127.44, -0.213876 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202609 | 2,632,062.60, 2,695,032.48, 2,134,948.62, 208,819.93, 323,414.49, -114,594.56, -0.354327 | 2,632,062.60, 2,695,032.48, 2,134,948.62, 208,819.93, 323,414.49, -114,594.56, -0.354327 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202610 | 2,681,274.40, 2,747,140.01, 2,181,235.88, 354,515.20, 405,379.17, -50,863.97, -0.125473 | 2,681,274.40, 2,747,140.01, 2,181,235.88, 354,515.20, 405,379.17, -50,863.97, -0.125473 | yes |
| Executive Overview | Revenue and EBITDA trend, nothing chosen: all months · 202611 | 2,727,712.59, 2,801,309.54, 2,204,836.11, 315,503.35, 371,502.79, -55,999.44, -0.150738 | 2,727,712.59, 2,801,309.54, 2,204,836.11, 315,503.35, 371,502.79, -55,999.44, -0.150738 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202410 | 1,802,445.75, 1,822,908.42, blank, 145,558.67, 168,284.04, -22,725.37, -0.135042 | 1,802,445.75, 1,822,908.42, blank, 145,558.67, 168,284.04, -22,725.37, -0.135042 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202411 | 1,822,456.09, 1,850,504.20, blank, 148,119.50, 165,496.04, -17,376.54, -0.104997 | 1,822,456.09, 1,850,504.20, blank, 148,119.50, 165,496.04, -17,376.54, -0.104997 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202412 | 1,832,152.26, 1,862,178.25, blank, 81,169.69, 116,734.37, -35,564.68, -0.304663 | 1,832,152.26, 1,862,178.25, blank, 81,169.69, 116,734.37, -35,564.68, -0.304663 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202501 | 1,855,200.61, 1,914,017.26, blank, 137,351.71, 183,951.19, -46,599.48, -0.253325 | 1,855,200.61, 1,914,017.26, blank, 137,351.71, 183,951.19, -46,599.48, -0.253325 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202502 | 1,897,561.97, 1,951,831.89, blank, 118,273.02, 130,934.53, -12,661.51, -0.096701 | 1,897,561.97, 1,951,831.89, blank, 118,273.02, 130,934.53, -12,661.51, -0.096701 | yes |
| Executive Overview | Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data · 202503 | 1,947,589.78, 1,994,590.45, blank, 78,286.79, 120,444.32, -42,157.53, -0.350017 | 1,947,589.78, 1,994,590.45, blank, 78,286.79, 120,444.32, -42,157.53, -0.350017 | yes |
| Executive Overview | Subtitle text of the selection-window charts, nothing chosen | all months of the selection | all months of the selection | yes |
| Executive Overview | Subtitle text of the selection-window charts, month chosen | 12 months ending Jun 2026 | 12 months ending Jun 2026 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202507 | 1,867,063.36, 1,844,118.40 | 1,867,063.36, 1,844,118.40 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202508 | 1,844,133.28, 1,867,374.47 | 1,844,133.28, 1,867,374.47 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202509 | 2,007,834.40, 1,982,271.55 | 2,007,834.40, 1,982,271.55 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202510 | 1,995,559.99, 1,966,249.05 | 1,995,559.99, 1,966,249.05 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202511 | 2,025,607.28, 2,011,125.13 | 2,025,607.28, 2,011,125.13 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202512 | 2,141,727.12, 2,070,902.35 | 2,141,727.12, 2,070,902.35 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202601 | 2,084,849.41, 2,049,633.58 | 2,084,849.41, 2,049,633.58 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202602 | 2,170,299.15, 2,137,261.04 | 2,170,299.15, 2,137,261.04 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202603 | 2,274,402.00, 2,212,237.23 | 2,274,402.00, 2,212,237.23 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202604 | 2,179,511.05, 2,180,284.84 | 2,179,511.05, 2,180,284.84 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202605 | 2,259,519.02, 2,198,012.15 | 2,259,519.02, 2,198,012.15 | yes |
| Cost & Profitability | Cost structure trend by month, Jun 2026 chosen (month / costs / budget) · 202606 | 2,259,970.28, 2,244,536.98 | 2,259,970.28, 2,244,536.98 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202410 | 1,656,887.08, 1,654,624.38 | 1,656,887.08, 1,654,624.38 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202411 | 1,674,336.59, 1,685,008.16 | 1,674,336.59, 1,685,008.16 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202412 | 1,750,982.57, 1,745,443.88 | 1,750,982.57, 1,745,443.88 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202501 | 1,717,848.90, 1,730,066.07 | 1,717,848.90, 1,730,066.07 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202502 | 1,779,288.95, 1,820,897.36 | 1,779,288.95, 1,820,897.36 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202503 | 1,869,302.99, 1,874,146.13 | 1,869,302.99, 1,874,146.13 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202504 | 1,830,142.12, 1,831,512.06 | 1,830,142.12, 1,831,512.06 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202505 | 1,823,217.31, 1,854,558.72 | 1,823,217.31, 1,854,558.72 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202506 | 1,905,591.46, 1,894,674.38 | 1,905,591.46, 1,894,674.38 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202507 | 1,867,063.36, 1,844,118.40 | 1,867,063.36, 1,844,118.40 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202508 | 1,844,133.28, 1,867,374.47 | 1,844,133.28, 1,867,374.47 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202509 | 2,007,834.40, 1,982,271.55 | 2,007,834.40, 1,982,271.55 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202510 | 1,995,559.99, 1,966,249.05 | 1,995,559.99, 1,966,249.05 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202511 | 2,025,607.28, 2,011,125.13 | 2,025,607.28, 2,011,125.13 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202512 | 2,141,727.12, 2,070,902.35 | 2,141,727.12, 2,070,902.35 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202601 | 2,084,849.41, 2,049,633.58 | 2,084,849.41, 2,049,633.58 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202602 | 2,170,299.15, 2,137,261.04 | 2,170,299.15, 2,137,261.04 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202603 | 2,274,402.00, 2,212,237.23 | 2,274,402.00, 2,212,237.23 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202604 | 2,179,511.05, 2,180,284.84 | 2,179,511.05, 2,180,284.84 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202605 | 2,259,519.02, 2,198,012.15 | 2,259,519.02, 2,198,012.15 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202606 | 2,259,970.28, 2,244,536.98 | 2,259,970.28, 2,244,536.98 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202607 | 2,231,957.26, 2,200,260.78 | 2,231,957.26, 2,200,260.78 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202608 | 2,218,569.04, 2,203,248.12 | 2,218,569.04, 2,203,248.12 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202609 | 2,423,242.67, 2,371,617.99 | 2,423,242.67, 2,371,617.99 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202610 | 2,326,759.20, 2,341,760.84 | 2,326,759.20, 2,341,760.84 | yes |
| Cost & Profitability | Cost structure trend by month, nothing chosen: all months · 202611 | 2,412,209.24, 2,429,806.75 | 2,412,209.24, 2,429,806.75 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202507 | 21,265.71, 18,746.00 | 21,265.71, 18,746.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202508 | 20,699.67, 18,746.00 | 20,699.67, 18,746.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202509 | 32,018.51, 24,102.00 | 32,018.51, 24,102.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202510 | 21,263.94, 21,424.00 | 21,263.94, 21,424.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202511 | 28,664.40, 21,424.00 | 28,664.40, 21,424.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202512 | 30,794.84, 26,780.00 | 30,794.84, 26,780.00 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202601 | 26,512.80, 22,066.72 | 26,512.80, 22,066.72 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202602 | 58,047.83, 46,891.78 | 58,047.83, 46,891.78 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202603 | 71,854.45, 52,408.46 | 71,854.45, 52,408.46 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202604 | 36,888.05, 33,100.08 | 36,888.05, 33,100.08 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202605 | 28,867.21, 22,066.72 | 28,867.21, 22,066.72 | yes |
| Account detail / Account invoices | Account detail, Professional Fees, monthly cost with Jun 2026 chosen (month / costs / budget) · 202606 | 27,779.89, 22,066.72 | 27,779.89, 22,066.72 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202507 | 847,386.92, 875,921.03 | 847,386.92, 875,921.03 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202508 | 850,238.64, 878,923.66 | 850,238.64, 878,923.66 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202509 | 904,548.13, 904,257.23 | 904,548.13, 904,257.23 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202510 | 895,551.71, 922,393.11 | 895,551.71, 922,393.11 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202511 | 929,037.80, 935,085.40 | 929,037.80, 935,085.40 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202512 | 917,038.39, 940,364.29 | 917,038.39, 940,364.29 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202601 | 969,168.64, 964,763.84 | 969,168.64, 964,763.84 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202602 | 962,448.73, 981,626.25 | 962,448.73, 981,626.25 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202603 | 959,319.11, 1,000,719.46 | 959,319.11, 1,000,719.46 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202604 | 983,986.06, 1,012,733.91 | 983,986.06, 1,012,733.91 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202605 | 1,039,512.47, 1,027,881.71 | 1,039,512.47, 1,027,881.71 | yes |
| Region tooltip | Region tooltip, EMEA, revenue vs budget with Jun 2026 chosen · 202606 | 1,004,229.64, 1,045,485.29 | 1,004,229.64, 1,045,485.29 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20251 | 374,847.86, 450,514.45, -75,666.59, -0.167956 | 374,847.86, 450,514.45, -75,666.59, -0.167956 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20252 | 333,911.52, 435,330.04, -101,418.52, -0.232969 | 333,911.52, 435,330.04, -101,418.52, -0.232969 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20253 | 440,558.55, 584,040.49, -143,481.94, -0.245671 | 440,558.55, 584,040.49, -143,481.94, -0.245671 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20254 | 543,067.03, 754,989.05, -211,922.02, -0.280695 | 543,067.03, 754,989.05, -211,922.02, -0.280695 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20261 | 459,378.64, 764,461.85, -305,083.21, -0.399082 | 459,378.64, 764,461.85, -305,083.21, -0.399082 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20262 | 515,442.86, 803,754.38, -288,311.52, -0.358706 | 515,442.86, 803,754.38, -288,311.52, -0.358706 | yes |
| Executive Overview | EBITDA by quarter, FY26 Q3 chosen (a finished quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20263 | 708,093.97, 950,042.48, -241,948.51, -0.254671 | 708,093.97, 950,042.48, -241,948.51, -0.254671 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20251 | 374,847.86, 450,514.45, -75,666.59, -0.167956 | 374,847.86, 450,514.45, -75,666.59, -0.167956 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20252 | 333,911.52, 435,330.04, -101,418.52, -0.232969 | 333,911.52, 435,330.04, -101,418.52, -0.232969 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20253 | 440,558.55, 584,040.49, -143,481.94, -0.245671 | 440,558.55, 584,040.49, -143,481.94, -0.245671 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20254 | 543,067.03, 754,989.05, -211,922.02, -0.280695 | 543,067.03, 754,989.05, -211,922.02, -0.280695 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20261 | 459,378.64, 764,461.85, -305,083.21, -0.399082 | 459,378.64, 764,461.85, -305,083.21, -0.399082 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20262 | 515,442.86, 803,754.38, -288,311.52, -0.358706 | 515,442.86, 803,754.38, -288,311.52, -0.358706 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20263 | 708,093.97, 950,042.48, -241,948.51, -0.254671 | 708,093.97, 950,042.48, -241,948.51, -0.254671 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20264 | 819,305.12, 1,138,901.99, -319,596.87, -0.280618 | 819,305.12, 1,138,901.99, -319,596.87, -0.280618 | yes |
| Executive Overview | EBITDA by quarter, FY27 Q1 chosen (the current part quarter): every quarter up to it (quarter / actual / budget / variance / variance %) · 20271 | 670,018.55, 776,881.96, -106,863.41, -0.137554 | 670,018.55, 776,881.96, -106,863.41, -0.137554 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202410 | 145,558.67, 168,284.04, -22,725.37, -0.135042 | 145,558.67, 168,284.04, -22,725.37, -0.135042 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202411 | 148,119.50, 165,496.04, -17,376.54, -0.104997 | 148,119.50, 165,496.04, -17,376.54, -0.104997 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202412 | 81,169.69, 116,734.37, -35,564.68, -0.304663 | 81,169.69, 116,734.37, -35,564.68, -0.304663 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202501 | 137,351.71, 183,951.19, -46,599.48, -0.253325 | 137,351.71, 183,951.19, -46,599.48, -0.253325 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202502 | 118,273.02, 130,934.53, -12,661.51, -0.096701 | 118,273.02, 130,934.53, -12,661.51, -0.096701 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202503 | 78,286.79, 120,444.32, -42,157.53, -0.350017 | 78,286.79, 120,444.32, -42,157.53, -0.350017 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202504 | 130,010.92, 188,190.60, -58,179.68, -0.309153 | 130,010.92, 188,190.60, -58,179.68, -0.309153 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202505 | 174,722.70, 198,344.68, -23,621.98, -0.119096 | 174,722.70, 198,344.68, -23,621.98, -0.119096 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202506 | 135,824.93, 197,505.21, -61,680.28, -0.312297 | 135,824.93, 197,505.21, -61,680.28, -0.312297 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202507 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202508 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202509 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202510 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202511 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202512 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202601 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202602 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202603 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202604 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202605 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202606 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202607 | 286,563.37, 403,438.24, -116,874.87, -0.289697 | 286,563.37, 403,438.24, -116,874.87, -0.289697 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202608 | 323,921.82, 412,049.26, -88,127.44, -0.213876 | 323,921.82, 412,049.26, -88,127.44, -0.213876 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202609 | 208,819.93, 323,414.49, -114,594.56, -0.354327 | 208,819.93, 323,414.49, -114,594.56, -0.354327 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202610 | 354,515.20, 405,379.17, -50,863.97, -0.125473 | 354,515.20, 405,379.17, -50,863.97, -0.125473 | yes |
| Executive Overview | EBITDA by month, nothing chosen: the months, as before · 202611 | 315,503.35, 371,502.79, -55,999.44, -0.150738 | 315,503.35, 371,502.79, -55,999.44, -0.150738 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202507 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202508 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202509 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202510 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202511 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202512 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202601 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202602 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202603 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202604 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202605 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | EBITDA by month, Jun 2026 chosen: the 12 months ending at it · 202606 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202507 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202508 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202509 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202510 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202511 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202512 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202601 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202602 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202603 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202604 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202605 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | EBITDA by month, Jun 2026 and its quarter chosen: a month wins, the 12 months ending at it · 202606 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202510 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202511 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202512 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202601 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202602 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202603 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202604 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202605 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202606 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202607 | 286,563.37, 403,438.24, -116,874.87, -0.289697 | 286,563.37, 403,438.24, -116,874.87, -0.289697 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202608 | 323,921.82, 412,049.26, -88,127.44, -0.213876 | 323,921.82, 412,049.26, -88,127.44, -0.213876 | yes |
| Executive Overview | EBITDA by month, FY26 chosen: the months of that fiscal year · 202609 | 208,819.93, 323,414.49, -114,594.56, -0.354327 | 208,819.93, 323,414.49, -114,594.56, -0.354327 | yes |
| Executive Overview | Quarter axis label, the part quarter says how many months it has | FY27 Q1 (2 of 3 months) | FY27 Q1 (2 of 3 months) | yes |
| Executive Overview | Quarter axis label, a finished quarter has no note | FY26 Q3 | FY26 Q3 | yes |
| Executive Overview | Title with a quarter chosen | EBITDA by quarter | EBITDA by quarter | yes |
| Executive Overview | Title with nothing chosen | EBITDA by month | EBITDA by month | yes |
| Executive Overview | Subtitle with a quarter chosen | EUR M per quarter • hover for variance • up to FY26 Q3 • part quarter = actual months only | EUR M per quarter • hover for variance • up to FY26 Q3 • part quarter = actual months only | yes |
| Executive Overview | Subtitle with nothing chosen | EUR M per month • hover for actual, budget and variance • all months of the selection | EUR M per month • hover for actual, budget and variance • all months of the selection | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202507 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | 2,061,436.55, 2,121,521.01, blank, 194,373.19, 277,402.61, -83,029.42, -0.29931 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202508 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | 2,065,712.90, 2,130,011.76, blank, 221,579.62, 262,637.29, -41,057.67, -0.156328 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202509 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | 2,134,948.62, 2,197,220.70, blank, 127,114.22, 214,949.15, -87,834.93, -0.408631 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202510 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | 2,181,235.88, 2,243,334.71, 1,802,445.75, 185,675.89, 277,085.66, -91,409.77, -0.329897 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202511 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | 2,204,836.11, 2,277,123.66, 1,822,456.09, 179,228.83, 265,998.53, -86,769.70, -0.326204 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202512 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202601 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202602 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202603 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202604 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202605 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | Revenue and EBITDA by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202606 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202512 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | 2,236,201.04, 2,292,280.01, 1,832,152.26, 94,473.92, 221,377.66, -126,903.74, -0.573245 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202601 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | 2,304,853.49, 2,353,065.62, 1,855,200.61, 220,004.08, 303,432.04, -83,427.96, -0.274948 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202602 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | 2,343,581.47, 2,399,145.59, 1,897,561.97, 173,282.32, 261,884.55, -88,602.23, -0.338326 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202603 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | 2,396,558.46, 2,450,675.02, 1,947,589.78, 122,156.46, 238,437.79, -116,281.33, -0.48768 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202604 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | 2,420,380.01, 2,481,583.05, 1,960,153.04, 240,868.96, 301,298.21, -60,429.25, -0.200563 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202605 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | 2,467,202.97, 2,521,910.59, 1,997,940.01, 207,683.95, 323,898.44, -116,214.49, -0.358799 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202606 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | 2,519,511.34, 2,569,382.81, 2,041,416.39, 259,541.06, 324,845.83, -65,304.77, -0.201033 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202607 | 2,518,520.63, 2,603,699.02, 2,061,436.55, 286,563.37, 403,438.24, -116,874.87, -0.289697 | 2,518,520.63, 2,603,699.02, 2,061,436.55, 286,563.37, 403,438.24, -116,874.87, -0.289697 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202608 | 2,542,490.86, 2,615,297.38, 2,065,712.90, 323,921.82, 412,049.26, -88,127.44, -0.213876 | 2,542,490.86, 2,615,297.38, 2,065,712.90, 323,921.82, 412,049.26, -88,127.44, -0.213876 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202609 | 2,632,062.60, 2,695,032.48, 2,134,948.62, 208,819.93, 323,414.49, -114,594.56, -0.354327 | 2,632,062.60, 2,695,032.48, 2,134,948.62, 208,819.93, 323,414.49, -114,594.56, -0.354327 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202610 | 2,681,274.40, 2,747,140.01, 2,181,235.88, 354,515.20, 405,379.17, -50,863.97, -0.125473 | 2,681,274.40, 2,747,140.01, 2,181,235.88, 354,515.20, 405,379.17, -50,863.97, -0.125473 | yes |
| Executive Overview | Revenue and EBITDA by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202611 | 2,727,712.59, 2,801,309.54, 2,204,836.11, 315,503.35, 371,502.79, -55,999.44, -0.150738 | 2,727,712.59, 2,801,309.54, 2,204,836.11, 315,503.35, 371,502.79, -55,999.44, -0.150738 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20251 | 5,082,206.24 | 5,082,206.24 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20252 | 5,366,440.84 | 5,366,440.84 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20253 | 5,558,950.89 | 5,558,950.89 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20254 | 5,719,031.04 | 5,719,031.04 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20261 | 6,162,894.39 | 6,162,894.39 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20262 | 6,529,550.56 | 6,529,550.56 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen (a finished quarter): total costs (quarter / total costs) · 20263 | 6,699,000.35 | 6,699,000.35 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20251 | 1,289,221.57, 1,540,157.01, 1,431,416.50, 821,411.16 | 1,289,221.57, 1,540,157.01, 1,431,416.50, 821,411.16 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20252 | 1,380,769.29, 1,549,192.95, 1,516,689.39, 919,789.21 | 1,380,769.29, 1,549,192.95, 1,516,689.39, 919,789.21 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20253 | 1,421,222.28, 1,651,523.27, 1,580,234.67, 905,970.67 | 1,421,222.28, 1,651,523.27, 1,580,234.67, 905,970.67 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20254 | 1,508,287.89, 1,665,272.08, 1,640,986.81, 904,484.26 | 1,508,287.89, 1,665,272.08, 1,640,986.81, 904,484.26 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20261 | 1,558,106.40, 1,947,224.51, 1,704,000.68, 953,562.80 | 1,558,106.40, 1,947,224.51, 1,704,000.68, 953,562.80 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20262 | 1,672,833.19, 1,979,283.67, 1,810,461.25, 1,066,972.45 | 1,672,833.19, 1,979,283.67, 1,810,461.25, 1,066,972.45 | yes |
| P&L Analysis | Cost structure by quarter, FY26 Q3 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20263 | 1,743,498.12, 2,061,369.76, 1,848,213.84, 1,045,918.63 | 1,743,498.12, 2,061,369.76, 1,848,213.84, 1,045,918.63 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20251 | 5,082,206.24 | 5,082,206.24 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20252 | 5,366,440.84 | 5,366,440.84 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20253 | 5,558,950.89 | 5,558,950.89 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20254 | 5,719,031.04 | 5,719,031.04 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20261 | 6,162,894.39 | 6,162,894.39 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20262 | 6,529,550.56 | 6,529,550.56 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20263 | 6,699,000.35 | 6,699,000.35 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20264 | 6,873,768.97 | 6,873,768.97 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen (the current part quarter): total costs (quarter / total costs) · 20271 | 4,738,968.44 | 4,738,968.44 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20251 | 1,289,221.57, 1,540,157.01, 1,431,416.50, 821,411.16 | 1,289,221.57, 1,540,157.01, 1,431,416.50, 821,411.16 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20252 | 1,380,769.29, 1,549,192.95, 1,516,689.39, 919,789.21 | 1,380,769.29, 1,549,192.95, 1,516,689.39, 919,789.21 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20253 | 1,421,222.28, 1,651,523.27, 1,580,234.67, 905,970.67 | 1,421,222.28, 1,651,523.27, 1,580,234.67, 905,970.67 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20254 | 1,508,287.89, 1,665,272.08, 1,640,986.81, 904,484.26 | 1,508,287.89, 1,665,272.08, 1,640,986.81, 904,484.26 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20261 | 1,558,106.40, 1,947,224.51, 1,704,000.68, 953,562.80 | 1,558,106.40, 1,947,224.51, 1,704,000.68, 953,562.80 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20262 | 1,672,833.19, 1,979,283.67, 1,810,461.25, 1,066,972.45 | 1,672,833.19, 1,979,283.67, 1,810,461.25, 1,066,972.45 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20263 | 1,743,498.12, 2,061,369.76, 1,848,213.84, 1,045,918.63 | 1,743,498.12, 2,061,369.76, 1,848,213.84, 1,045,918.63 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20264 | 1,806,973.55, 2,106,379.96, 1,913,918.01, 1,046,497.45 | 1,806,973.55, 2,106,379.96, 1,913,918.01, 1,046,497.45 | yes |
| P&L Analysis | Cost structure by quarter, FY27 Q1 chosen: the four stacked sections (quarter / COGS / S&M / R&D / G&A) · 20271 | 1,244,213.16, 1,480,523.68, 1,300,916.21, 713,315.39 | 1,244,213.16, 1,480,523.68, 1,300,916.21, 713,315.39 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202507 | 501,378.60, 526,067.85, 541,741.78, 297,875.13 | 501,378.60, 526,067.85, 541,741.78, 297,875.13 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202508 | 495,114.48, 511,850.09, 542,580.59, 294,588.12 | 495,114.48, 511,850.09, 542,580.59, 294,588.12 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202509 | 511,794.81, 627,354.14, 556,664.44, 312,021.01 | 511,794.81, 627,354.14, 556,664.44, 312,021.01 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202510 | 508,922.71, 614,382.67, 562,326.74, 309,927.87 | 508,922.71, 614,382.67, 562,326.74, 309,927.87 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202511 | 514,571.91, 625,627.87, 566,901.39, 318,506.11 | 514,571.91, 625,627.87, 566,901.39, 318,506.11 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202512 | 534,611.78, 707,213.97, 574,772.55, 325,128.82 | 534,611.78, 707,213.97, 574,772.55, 325,128.82 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202601 | 550,706.28, 617,400.42, 592,706.63, 324,036.08 | 550,706.28, 617,400.42, 592,706.63, 324,036.08 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202602 | 558,734.68, 642,784.02, 603,878.47, 364,901.98 | 558,734.68, 642,784.02, 603,878.47, 364,901.98 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202603 | 563,392.23, 719,099.23, 613,876.15, 378,034.39 | 563,392.23, 719,099.23, 613,876.15, 378,034.39 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202604 | 567,122.70, 657,168.03, 600,960.39, 354,259.93 | 567,122.70, 657,168.03, 600,960.39, 354,259.93 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202605 | 584,178.70, 707,606.64, 623,315.42, 344,418.26 | 584,178.70, 707,606.64, 623,315.42, 344,418.26 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the four stacked sections (month / COGS / S&M / R&D / G&A) · 202606 | 592,196.72, 696,595.09, 623,938.03, 347,240.44 | 592,196.72, 696,595.09, 623,938.03, 347,240.44 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202410 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202411 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202412 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202501 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202502 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202503 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202504 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202505 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202506 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202507 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202508 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202509 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202510 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202511 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202512 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202601 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202602 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202603 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202604 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202605 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202606 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202607 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202608 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202609 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202610 | 0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the four sections add up to the total costs · 202611 | -0 | 0 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202410 | 1,656,887.08 | 1,656,887.08 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202411 | 1,674,336.59 | 1,674,336.59 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202412 | 1,750,982.57 | 1,750,982.57 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202501 | 1,717,848.90 | 1,717,848.90 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202502 | 1,779,288.95 | 1,779,288.95 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202503 | 1,869,302.99 | 1,869,302.99 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202504 | 1,830,142.12 | 1,830,142.12 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202505 | 1,823,217.31 | 1,823,217.31 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202506 | 1,905,591.46 | 1,905,591.46 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202507 | 1,867,063.36 | 1,867,063.36 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202508 | 1,844,133.28 | 1,844,133.28 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202509 | 2,007,834.40 | 2,007,834.40 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202510 | 1,995,559.99 | 1,995,559.99 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202511 | 2,025,607.28 | 2,025,607.28 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202512 | 2,141,727.12 | 2,141,727.12 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202601 | 2,084,849.41 | 2,084,849.41 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202602 | 2,170,299.15 | 2,170,299.15 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202603 | 2,274,402.00 | 2,274,402.00 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202604 | 2,179,511.05 | 2,179,511.05 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202605 | 2,259,519.02 | 2,259,519.02 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202606 | 2,259,970.28 | 2,259,970.28 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202607 | 2,231,957.26 | 2,231,957.26 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202608 | 2,218,569.04 | 2,218,569.04 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202609 | 2,423,242.67 | 2,423,242.67 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202610 | 2,326,759.20 | 2,326,759.20 | yes |
| P&L Analysis | Cost structure by month, nothing chosen: the months, as before · 202611 | 2,412,209.24 | 2,412,209.24 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202507 | 1,867,063.36 | 1,867,063.36 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202508 | 1,844,133.28 | 1,844,133.28 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202509 | 2,007,834.40 | 2,007,834.40 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202510 | 1,995,559.99 | 1,995,559.99 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202511 | 2,025,607.28 | 2,025,607.28 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202512 | 2,141,727.12 | 2,141,727.12 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202601 | 2,084,849.41 | 2,084,849.41 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202602 | 2,170,299.15 | 2,170,299.15 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202603 | 2,274,402.00 | 2,274,402.00 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202604 | 2,179,511.05 | 2,179,511.05 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202605 | 2,259,519.02 | 2,259,519.02 | yes |
| P&L Analysis | Cost structure by month, Jun 2026 chosen: the 12 months ending at it · 202606 | 2,259,970.28 | 2,259,970.28 | yes |
| P&L Analysis | Cost structure: the monthly chart is filled when nothing is chosen (mode 1), the quarter chart is not | 1 | 1 | yes |
| P&L Analysis | Cost structure: with a quarter chosen the monthly chart is empty and the quarter chart is filled | 10 | 10 | yes |
| P&L Analysis | Cost structure: with a month chosen the monthly chart is filled | 1 | 1 | yes |
| P&L Analysis | Cost structure: with a month and its quarter chosen the monthly chart is filled | 1 | 1 | yes |
| P&L Analysis | Cost structure subtitle with a quarter chosen | EUR M per quarter and cost type • up to FY26 Q3 • part quarter = actual months only • ignores Period basis | EUR M per quarter and cost type • up to FY26 Q3 • part quarter = actual months only • ignores Period basis | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202507 | 0.756782, 0.09429 | 0.756782, 0.09429 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202508 | 0.760318, 0.107265 | 0.760318, 0.107265 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202509 | 0.760278, 0.05954 | 0.760278, 0.05954 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202510 | 0.766681, 0.085124 | 0.766681, 0.085124 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202511 | 0.766617, 0.081289 | 0.766617, 0.081289 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202512 | 0.760929, 0.042248 | 0.760929, 0.042248 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202601 | 0.761067, 0.095453 | 0.761067, 0.095453 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202602 | 0.761589, 0.073939 | 0.761589, 0.073939 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202603 | 0.764916, 0.050972 | 0.764916, 0.050972 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202604 | 0.765689, 0.099517 | 0.765689, 0.099517 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202605 | 0.763222, 0.084178 | 0.763222, 0.084178 | yes |
| P&L Analysis | Margins by month with FY26 Q3 chosen: the 12 months ending at its last actual month (Jun 2026) · 202606 | 0.764956, 0.103012 | 0.764956, 0.103012 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202512 | 0.760929, 0.042248 | 0.760929, 0.042248 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202601 | 0.761067, 0.095453 | 0.761067, 0.095453 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202602 | 0.761589, 0.073939 | 0.761589, 0.073939 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202603 | 0.764916, 0.050972 | 0.764916, 0.050972 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202604 | 0.765689, 0.099517 | 0.765689, 0.099517 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202605 | 0.763222, 0.084178 | 0.763222, 0.084178 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202606 | 0.764956, 0.103012 | 0.764956, 0.103012 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202607 | 0.763622, 0.113782 | 0.763622, 0.113782 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202608 | 0.765772, 0.127403 | 0.765772, 0.127403 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202609 | 0.765914, 0.079337 | 0.765914, 0.079337 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202610 | 0.769725, 0.132219 | 0.769725, 0.132219 | yes |
| P&L Analysis | Margins by month with FY27 Q1 chosen: the 12 months ending at its last actual month (Nov 2026) · 202611 | 0.770217, 0.115666 | 0.770217, 0.115666 | yes |
| AP & Automation | Invoices processed (tile) | 40 | 40 | yes |
| AP & Automation | Invoices posted (tile) | 38 | 38 | yes |
| AP & Automation | Invoices reversed (tile) | 2 | 2 | yes |
| AP & Automation | Processed, last 30 days (subtitle, follows today's date) | 22 | 22 | yes |
| AP & Automation | Posted, last 30 days (subtitle) | 20 | 20 | yes |
| AP & Automation | Reversed, last 30 days (subtitle) | 2 | 2 | yes |
| AP & Automation | Net spend, posted, net of VAT (tile) | 1,243,553.17 | 1,243,553.17 | yes |
| AP & Automation | Auto-coding accuracy (tile) | 0.902778 | 0.902778 | yes |
| AP & Automation | Auto-coding accuracy subtitle | 65 of 72 lines kept | 65 of 72 lines kept | yes |
| AP & Automation | Average extraction confidence (tile) | 0.9105 | 0.9105 | yes |
| AP & Automation | Average processing seconds (tile) | 8.0965 | 8.0965 | yes |
| AP & Automation | AI cost per invoice, USD (tile) | 0.019371 | 0.019371 | yes |
| AP & Automation | Slowest invoice, seconds (tile subtitle) | slowest 13.7 s | slowest 13.7 s | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 12 Oct | 4, blank | 4, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 16 Nov | 5, blank | 5, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 19 Oct | 4, blank | 4, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 2 Nov | 5, blank | 5, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 23 Nov | 4, blank | 4, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 26 Oct | 6, blank | 6, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 5 Oct | 4, blank | 4, blank | yes |
| AP & Automation | Invoices per week (week / posted / reversed) · Wk 9 Nov | 6, 2 | 6, 2 | yes |
| AP & Automation | Spend by account: Marketing Programs | 300,780.84 | 300,780.84 | yes |
| AP & Automation | Spend by account: Professional Fees | 264,000.56 | 264,000.56 | yes |
| AP & Automation | Spend by account: Rent & Facilities | 242,407.97 | 242,407.97 | yes |
| AP & Automation | Spend by department: General & Administrative | 557,894.05 | 557,894.05 | yes |
| AP & Automation | Spend by department: Cloud Operations | 326,400.43 | 326,400.43 | yes |
| AP & Automation | Spend by department: Marketing | 300,780.84 | 300,780.84 | yes |
| AP & Automation | Spend by vendor: Harborview Workspaces Ltd | 228,523.22 | 228,523.22 | yes |
| AP & Automation | Spend by vendor: Northgate Facilities GmbH | 172,098.90 | 172,098.90 | yes |
| AP & Automation | Spend by vendor: Quillpoint Legal LLP | 146,328.88 | 146,328.88 | yes |
| Account detail / Account invoices | Professional Fees: invoices with lines on the account | 7 | 7 | yes |
| Account detail / Account invoices | Professional Fees: net spend of those invoices | 264,000.56 | 264,000.56 | yes |
| Invoice detail | Invoice 1 (INV-CLOU-27500): amount payable, EUR gross | 9,956.08 | 9,956.08 | yes |
| Invoice detail | Invoice 1: journal debit total | 9,956.08 | 9,956.08 | yes |
| Invoice detail | Invoice 1: journal credit total | 9,956.08 | 9,956.08 | yes |
| Invoice detail | Invoice 1: balance check text | Balanced: debit = credit | Balanced: debit = credit | yes |
| Invoice detail | Invoice 1: journal entries | 1 | 1 | yes |
| Invoice detail | Invoice 9 (INV-MERI-76520): amount payable, EUR gross | 40,982.26 | 40,982.26 | yes |
| Invoice detail | Invoice 9: journal debit total | 81,964.52 | 81,964.52 | yes |
| Invoice detail | Invoice 9: journal credit total | 81,964.52 | 81,964.52 | yes |
| Invoice detail | Invoice 9: balance check text | Balanced: debit = credit | Balanced: debit = credit | yes |
| Invoice detail | Invoice 9: journal entries | 2 | 2 | yes |
| Invoice detail | Invoice 1: number shown | INV-CLOU-27500 | INV-CLOU-27500 | yes |
