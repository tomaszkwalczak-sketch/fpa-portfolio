// The (?) texts of the Adjust page, in plain English.
export const TIPS = {
  page: 'Management changes on top of the driver forecast, for what the drivers cannot know: a signed contract, a one-off fee, a planned saving.\nEach one needs a reason. It can be switched off without deleting it, and it applies to every scenario.',
  total: 'What all switched-on adjustments together do to 12 months of EBITDA in the scenario shown. More revenue adds to it; more cost takes from it.',
  what: 'The line of the P&L you change. Choose revenue or cost, then (for cost) the cost type and the function, then the account.\nA revenue adjustment changes revenue, EBITDA and cash, but not ARR: ARR comes from the drivers.',
  where:
    'A label for the reader. The numbers change for the whole account.\nAfter publishing, Power BI spreads the amount over regions or departments in their usual shares; it does not put it all on the one named here.',
  when: 'The forecast months that change: a range from one month to another, or months picked one by one.',
  how: 'Increase: add to each month.\nDecrease: take away from each month (this is where a saving goes).\nShift timing: move an amount out of these months into one other month.\nReplace value: set each month to the number you give.',
  unit: '€: an amount in euro.\n%: a share of what the drivers give for that month, before any adjustment.',
  spread: 'Per month: the amount in every month chosen.\nTotal, spread evenly: the amount once, divided equally over the months chosen.',
  amount: 'A number above zero; to lower a line choose Decrease. For Replace value: the new amount of each month, zero or more.',
  target: 'The month that receives the amount taken out of the others. It cannot be one of them.',
  why: 'Why the forecast should differ from the drivers. It is shown with the number in the P&L and in the Excel export.',
  preview:
    'The chosen account in the scenario shown, month by month: without this adjustment, with it, and the difference. Calculated by the engine; nothing is saved yet.',
}
