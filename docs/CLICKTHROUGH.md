# Click-through checklist: Power BI report (milestone 2.4)

This list is for **look and behaviour**: what changes when you click, and whether it reads well. It has no figures to compare. Every number in the
report is checked by Claude, by DAX against SQL, in `powerbi/tests/verify_numbers_24.md` (one table: page, value, DAX, SQL, OK).

Power BI Desktop on this PC prints Polish formats (decimal commas, "Wszystkie" = All in slicers); that is expected, formats are checked in the service in Phase 3 (PBI-02).
Do not save anything from Desktop. **Reset filters** (on every page) clears the slicers of the page.

Tick each row. If something differs, write down the page, what you clicked and what you saw.

## 0. Whole report
| # | Do | You should see |
|---|---|---|
| 0.1 | Click each of the 9 tabs in the top bar | The page opens, its tab is highlighted, no tab text is cut off |
| 0.2 | Look at the bottom of every page | The grey "SYNTHETIC DEMO DATA ..." footer |
| 0.3 | Look for white boxes, empty charts or "Can't display this visual" | None |

## 1. Executive Overview
| # | Do | You should see |
|---|---|---|
| 1.1 | Choose a month in the Month slicer, then **Reset filters** | The five tiles, the table and the charts follow the month; Reset returns to the full view |
| 1.2 | Look at the two trend charts ("Revenue: actual vs budget vs prior year", "EBITDA by month") with nothing chosen | The full history, month by month; the subtitle says "all months of the selection" |
| 1.3 | Choose a month in the middle of the history | Both charts now show the **12 months ending at that month** (not a single point); the subtitle says "12 months ending ..."; hovering an EBITDA month shows actual, budget and variance |
| 1.4 | Choose a fiscal year instead of a month | The charts show the months of that fiscal year |
| 1.5 | Clear everything, then choose a quarter in the **Quarter** slicer (between Fiscal year and Month) | The EBITDA chart becomes **"EBITDA by quarter"**: the quarters from the first one up to the chosen one (FY25 Q1, Q2, ...); the revenue chart still shows months (the 12 ending at the quarter's last month); the tiles follow the quarter |
| 1.6 | Choose the current quarter (the newest one in the list) | The last bar is the part quarter and its label says how many months it has; its budget bar only covers the same months |
| 1.7 | With a quarter chosen, also choose a month | The month wins: the chart goes back to months (12 ending at that month) |
| 1.8 | Click **Reset filters** | Quarter and the other slicers clear; the charts return to the full monthly history |

## 2. P&L Analysis
| # | Do | You should see |
|---|---|---|
| 2.1 | Change **Period basis** (Month to date, Quarter to date, Year to date, Rolling 12 months) | The P&L statement **and** the "Cost breakdown by account" bars change together; the subtitle of the cost breakdown names the basis |
| 2.2 | While Period basis is changed, look at the two charts at the bottom ("Gross margin and EBITDA margin", "Cost structure") | They do **not** change, and their subtitles say "not affected by Period basis" |
| 2.2a | With no month chosen, look at those two charts | The full history, month by month (cost structure is monthly, stacked by P&L section, with its own colour legend above the bars) |
| 2.2b | Choose a month in the Month slicer | Both charts show the **12 months ending at that month**; on the two margin lines the chosen month carries a **gold diamond** (the cost bars have no marker, no total and no numbers); the subtitles say "12 months ending ...". Clear the month: the diamond disappears and the full history returns |
| 2.2c | Choose a quarter in the Quarter slicer (it is the same slicer as on Executive Overview: the choice carries over) | "Cost structure" shows the **quarters** up to the chosen one, stacked by P&L section, with the **amount of each cost type printed in every bar**; there is **no total and no marker**; the subtitle says "per quarter and cost type"; with a month, a year or nothing chosen the same chart is monthly with no numbers on the bars; the two margin charts stay monthly (12 months ending at the quarter's last month) |
| 2.3 | Choose a Region or a Product | Everything on the page narrows, including the cost breakdown |
| 2.4 | **Right-click a bar in "Cost breakdown by account" → Drill through → Account detail** | The hidden page "Account detail" for that account (section 10) |

## 3. Revenue & SaaS Performance
| # | Do | You should see |
|---|---|---|
| 3.1 | Look at the slicer row | Fiscal year, Region, Product and Customer segment are **buttons** (all items visible, none hidden behind an arrow); only Month is a dropdown |
| 3.2 | Click **SMB** in Customer segment | The tiles and charts narrow to SMB. The segment donut **keeps all three slices**, SMB in its strong colour, the others pale; click SMB again to clear |
| 3.3 | **Ctrl+click** a second segment | Both segments are highlighted in the donut |
| 3.4 | Choose one month in the Month slicer (for example a month in the middle of the history) | "ARR trend vs budget" shows the 12 months that **end** at that month (not a single point), and its subtitle says so. The two retention charts do the same |
| 3.5 | Choose a very early month | The retention charts are empty and their subtitle explains why (retention needs 12 months of history, and names the first month with data). The ARR chart says when the data starts |
| 3.6 | Open the Month dropdown | The list opens over the tiles below it. This is how a long dropdown list works in Power BI; it is the only dropdown left on the page (the short lists are buttons) |
| 3.7 | **Hover over a region bar** in "Revenue by region" | A small tooltip page for that region appears; with a month chosen its chart shows the 12 months ending at that month |
| 3.8 | Click **Reset filters** | The page returns to the full view |

## 4. Cost & Profitability Analysis
| # | Do | You should see |
|---|---|---|
| 4.1 | Choose a Product or a Region, then **Reset filters** | The tiles and charts follow, and return |
| 4.1a | Choose a month in the Month slicer | "Cost structure trend" shows the **12 months ending at that month**; with no month chosen it shows the full history |
| 4.2 | Look at "Profitability by region and product" | Coloured cells (green high, red low) with totals |

## 5. Forecasting & Scenarios
| # | Do | You should see |
|---|---|---|
| 5.1 | Choose Forecast case = Downside, then Upside | The four tiles switch case; the charts keep showing all three cases |
| 5.2 | Look at "Revenue: history vs forecast cases" and "Cash position" | **No scrollbar.** 12 actual months followed by the 12 forecast months; the Base, Upside and Downside lines are visible; the legend lists only lines that are drawn |
| 5.3 | Look at "Rolling 12-month revenue and EBITDA" | Columns = revenue on the left axis (starts at zero, nothing cut off); a teal line = EBITDA on its own right axis with real values on the ticks; every point of the line carries its margin % as a label |
| 5.4 | Hover over a column or a point | A tooltip with the values appears |

## 6. Forecast Versions
| # | Do | You should see |
|---|---|---|
| 6.1 | Look at the page with nothing chosen | In both error charts one version stands out (strong colour, its numbers printed); the others are pale. It is the newest version that already has scored months |
| 6.2 | Choose another version in **Version** | The strong version moves in both error charts; the line chart and the tiles switch to the chosen version |
| 6.3 | Choose **Revenue**, then **EBITDA**, then **ARR** in **Accuracy metric (error charts)** | **Both** error charts change each time, and the subtitle of the first one names the metric |
| 6.4 | Change **Chart metric (line chart)** | Only the line chart changes (it is a different slicer, named so) |
| 6.5 | Read the plain-English line in each error card | It says in one or two sentences what the chart shows; the text is not cut off |
| 6.6 | Choose a version in **Compare with** | The compare line and the "What changed" table follow it |
| 6.7 | Open **Version**: look at the list | Three headings (Latest official, Earlier official forecasts, Visitor versions) with the versions under them, newest first |
| 6.8 | Choose ★ FC Dec-26 and leave **Compare with** empty | The note at the top right, the chart title and "What changed" say it is compared with the previous official forecast (★ FC Nov-26) |
| 6.9 | Choose the oldest official version | It is compared with the System Base and the note says no earlier official forecast exists |

## 7. Full-Year Outlook
| # | Do | You should see |
|---|---|---|
| 7.1 | Open the **Forecast source** slicer | System Base and only the versions that reach the end of the fiscal year |
| 7.2 | Choose another source | The four tiles, the table, the bridge and the evolution chart switch; the gold reference line under each tile shows the other source |
| 7.3 | In "Show accounts for" click Revenue (then also Cost of Goods Sold) | The accounts of those lines appear in the table; click again to hide them |
| 7.4 | Click Revenue / EBITDA / ARR / Cash above the evolution chart | The chart changes metric |
| 7.5 | Choose an earlier fiscal year in the Fiscal year slicer | The page shows that (finished) year; choose the current one again |

## 8. Outlook Drivers
| # | Do | You should see |
|---|---|---|
| 8.1 | Read the name of the third slicer and open it | "Metric (phasing and gap charts)", with **Revenue, EBITDA and ARR** only (every one of them has a region and product split, so no chart is ever empty) |
| 8.2 | Change that slicer | The phasing, gap-by-month, region and product charts change. The **two gap bridges do not** (their titles say "ARR only" and "cash only") |
| 8.3 | Look at "ARR gap bridge · ARR only" | The bars **start at zero** and hang below it: opening gap, new business, expansion, contraction, churn, then a blue bar for the total gap. Red = worse than budget; every bar has a label in EUR k |
| 8.3a | Look at "Cash gap bridge · cash only" (next to the ARR bridge) | The same kind of chart for cash: opening gap, EBITDA, taxes, interest, working capital, capex, then a blue total bar; bars start at zero, red = worse than budget, every bar labelled in EUR k |
| 8.4 | Choose another Forecast source | Both bridges change; the last bar of each always equals the running total of the steps before it |
| 8.5 | Look at "Gap to budget by month", with Revenue, EBITDA and ARR in turn | There is **no legend** (so it never lists a line that is not drawn); the subtitle says what the colours mean, and for ARR that there is no running total |
| 8.6 | Look at the bottom row (region and product charts) and the whole page | Nothing is cut off or overlapping; the category names sit next to their bars in the same way in both charts |

## 9. AP & Automation
| # | Do | You should see |
|---|---|---|
| 9.1 | Choose a Vendor, then a Status, then **Reset filters** | The tiles and charts follow and return |
| 9.2 | In "Recent invoices" **right-click an invoice → Drill through → Invoice detail** (try a normal one, then a reversed one) | The hidden page "Invoice detail" (section 12) |

## 10. Account detail (hidden, from P&L Analysis)
| # | Do | You should see |
|---|---|---|
| 10.1 | From P&L Analysis, right-click the **Professional Fees** bar → Drill through → Account detail | Cost tiles, a department table, the monthly chart and the table "Invoices from the AP app on this account" |
| 10.1a | Do the drill-through from P&L Analysis with a month chosen there | The monthly chart shows the 12 months ending at that month (the Month filter travels with the drill-through) |
| 10.2 | Right-click a row of that table → Drill through → Account invoices | Section 11 |
| 10.3 | Click **← Back** | You return to P&L Analysis |

## 11. Account invoices (hidden)
| # | Do | You should see |
|---|---|---|
| 11.1 | Arrive from 10.2 | The invoices with lines on that account; the count and total agree with the table you came from |
| 11.2 | Right-click an invoice → Drill through → Invoice detail | Section 12 |

## 12. Invoice detail (hidden)
| # | Do | You should see |
|---|---|---|
| 12.1 | Open a normal invoice | Header tiles, lines, journal entries. **No empty white box** at the right of the "no conversion" line |
| 12.2 | Look at the journal and the check tile | "Balanced: debit = credit" |
| 12.3 | Open a reversed invoice | The history shows two entries (post and reversal), still balanced |
| 12.4 | Click **← Back** | You return to the page you came from |

A visitor-upload invoice shows "Visitor upload" and masked text with an amber note. There is none in `FinanceHub` today, so you cannot click one; it was tested on the seed copy (PBI-24).

## 13. Not checkable in Desktop (Phase 3, in the Power BI service)
- Number formats in an English browser (PBI-02).
- The "+" expansion of a matrix (the P&L outlook uses the "Show accounts for" slicer instead).
- That the Forecast source slicer and the data labels render as in Desktop; the AP "last 30 days" subtitles follow the service's date.
- Drill-through by click in the service, and the Publish-to-web link.
