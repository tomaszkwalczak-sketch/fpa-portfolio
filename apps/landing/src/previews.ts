// The four drawn mini product UIs of the hero fan and the tool tiles. The drawings are the mockup's; every number and every chart
// shape comes from src/content/figures.json (real FinanceHub figures). The functions return HTML strings and never use a style
// attribute (the Content-Security-Policy forbids them): data-dependent values go in data-* attributes and are applied by applyDynamicStyles.
import { amount, countChange, esc, money, percent, percentChange, scale, type Delta } from './format'
import type { Figures } from './content/figures'

export type PreviewKind = 'report' | 'studio' | 'invoice' | 'reconciliation'

const bar = (title: string, tag?: string) =>
  `<div class="ui-bar"><i></i><i></i><i></i><span>${esc(title)}</span>${tag ? `<span class="tag">${esc(tag)}</span>` : ''}</div>`

const kpi = (label: string, value: string, delta: Delta) =>
  `<div class="kpi"><small>${esc(label)}</small><b>${esc(value)}</b><em${delta.down ? ' class="dn"' : ''}>${esc(delta.text)}</em></div>`

/** Management report: four KPI tiles and twelve months of revenue (actual bars, then dashed forecast bars) against the budget line. */
export function reportChart(chart: Figures['report']['chart']): string {
  const all = [...chart.revenue, ...chart.budget]
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const height = (v: number) => scale(v, lo, hi, 40, 74) // the mockup's bar heights run from 40 to 74 of 100
  const bars = chart.revenue
    .map((v, i) => {
      const h = height(v)
      return `<rect x="${i * 25 + 6}" y="${(100 - h).toFixed(1)}" width="15" height="${h.toFixed(1)}" rx="2" class="${i >= chart.actualMonths ? 'bf' : 'ba'}"/>`
    })
    .join('')
  const line = chart.budget.map((v, i) => `${i * 25 + 13.5},${(100 - height(v)).toFixed(1)}`).join(' ')
  return `<svg class="ch" viewBox="0 0 306 104" preserveAspectRatio="none">${bars}<polyline class="bl" points="${line}"/></svg>`
}

function report(f: Figures): string {
  const r = f.report
  return `${bar(`Management report · ${r.periodLabel}`)}
<div class="ui-body">
 <div class="kpis">
  ${kpi('Revenue', money(r.revenueLtm), percentChange(r.revenueLtm, r.revenuePriorLtm))}
  ${kpi('EBITDA', money(r.ebitdaLtm), percentChange(r.ebitdaLtm, r.ebitdaPriorLtm))}
  ${kpi('Cash', money(r.cash), percentChange(r.cash, r.cashYearAgo))}
  ${kpi('Headcount', String(r.headcount), countChange(r.headcount, r.headcountYearAgo))}
 </div>
 ${reportChart(r.chart)}
</div>`
}

/** Forecast Studio: the last 12 actual months (solid), the Base forecast (dashed) and the Upside to Downside band. */
export function studioChart(s: Figures['studio']): string {
  const all = [...s.history, ...s.base, ...s.upside, ...s.downside]
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const y = (v: number) => (108 - scale(v, lo, hi, 40, 90) * 1.05).toFixed(1) // the mockup's value range 40 to 90, y = 108 - v * 1.05
  const x = (i: number) => i * 13 + 6
  const up = s.upside.map((v, i) => `${x(12 + i)},${y(v)}`)
  const down = s.downside.map((v, i) => `${x(12 + i)},${y(v)}`).reverse()
  const hist = s.history.map((v, i) => `${x(i)},${y(v)}`).join(' ')
  const last = `${x(s.history.length - 1)},${y(s.history[s.history.length - 1])}` // the dashed line starts where the solid one ends
  const base = s.base.map((v, i) => `${x(12 + i)},${y(v)}`).join(' ')
  return `<svg class="ch" viewBox="0 0 320 112" preserveAspectRatio="none">
   <polygon class="band" points="${[...up, ...down].join(' ')}"/>
   <polyline class="hist" points="${hist}"/>
   <polyline class="fcl" points="${last} ${base}"/>
   <line class="split" x1="${x(11.5)}" x2="${x(11.5)}" y1="4" y2="108"/>
  </svg>`
}

function studio(f: Figures): string {
  const s = f.studio
  return `${bar('Forecast Studio')}
<div class="fs"><div class="side"><i></i><i></i><i></i><i class="cur"></i><i></i><i></i></div>
 <div class="main">
  <div class="chips"><span class="on">Base</span><span>Upside</span><span>Downside</span></div>
  ${studioChart(s)}
  <div class="drv"><div><b>New ARR ${money(s.newArrPerMonth)}/mo</b><div class="sl" data-k="60"></div></div><div><b>Headcount ${s.headcount}</b><div class="sl" data-k="40"></div></div><div><b>EUR/USD ${s.eurUsd.toFixed(2)}</b><div class="sl" data-k="52"></div></div></div>
 </div></div>`
}

function invoice(f: Figures, tag?: string): string {
  const i = f.invoice
  return `${bar('AI Invoice Studio', tag)}
<div class="ui-body"><div class="inv">
 <div class="doc"><b>INVOICE</b><div class="ln hl w60"></div><div class="ln w80"></div><div class="ln"></div><div class="ln w60"></div><div class="ln"></div><div class="ln hl w60 right"></div></div>
 <div class="fields">
  <div class="fld ai"><span>Vendor</span>${esc(i.vendor)}</div>
  <div class="fld ai"><span>Gross</span>€${amount(i.gross)}</div>
  <div class="fld ai"><span>Account</span>${esc(i.accountCode)} ${esc(i.account)}</div>
  <div class="fld"><span>Confidence</span>${percent(i.confidence)}</div>
  <div class="postbtn">Review &amp; post</div>
 </div></div></div>`
}

/** The first word of a vendor name in capitals, the way a bank statement abbreviates it. */
const bankText = (vendor: string) => esc(vendor.split(' ')[0].toUpperCase())

/** A shortened bank text, so the fuzzy (amber) row shows a name that does not match the ledger letter for letter. */
const bankTextShort = (vendor: string) => {
  const word = vendor.split(' ')[0].toUpperCase()
  return esc(`${word.slice(0, Math.max(3, word.length - 2))}.`)
}

function reconciliation(f: Figures, tag?: string): string {
  const [a, b, c, d] = f.reconciliation
  const matched = 3
  return `${bar('Bank reconciliation', tag)}
<div class="ui-body"><div class="prog" data-w="${Math.round((matched / f.reconciliation.length) * 100)}"><i></i></div><div class="rec">
 <div><h5>Bank</h5><div class="rrow"><b>${amount(a.amount)}</b><span>${bankText(a.vendor)}</span></div><div class="rrow"><b>${amount(b.amount)}</b><span>${bankText(b.vendor)}</span></div><div class="rrow fz"><b>${amount(c.amount)}</b><span>${bankTextShort(c.vendor)}</span></div><div class="rrow no"><b>—</b><span>no bank line</span></div></div>
 <div><h5>Ledger</h5><div class="rrow"><b>${amount(a.amount)}</b><span>${esc(a.invoice)}</span></div><div class="rrow"><b>${amount(b.amount)}</b><span>${esc(b.invoice)}</span></div><div class="rrow fz"><b>${amount(c.amount)}</b><span>${esc(c.invoice)}</span></div><div class="rrow no"><b>${amount(d.amount)}</b><span>${esc(d.invoice)}</span></div></div>
</div></div>`
}

export function previewHtml(kind: PreviewKind, f: Figures, tag?: string): string {
  const inner = { report: () => report(f), studio: () => studio(f), invoice: () => invoice(f, tag), reconciliation: () => reconciliation(f, tag) }[kind]()
  return `<div class="ui-wrap"><div class="ui">${inner}</div></div>`
}

/** Fills every [data-ui] element. */
export function renderPreviews(root: ParentNode, f: Figures): void {
  root.querySelectorAll<HTMLElement>('[data-ui]').forEach((el) => {
    el.innerHTML = previewHtml(el.dataset.ui as PreviewKind, f, el.dataset.tag)
  })
  applyDynamicStyles(root)
}

/** Slider positions and the progress width come from data-* attributes; CSSOM is allowed by the Content-Security-Policy, style attributes are not. */
export function applyDynamicStyles(root: ParentNode): void {
  root.querySelectorAll<HTMLElement>('[data-k]').forEach((el) => el.style.setProperty('--k', `${el.dataset.k}%`))
  root.querySelectorAll<HTMLElement>('[data-w]').forEach((el) => el.style.setProperty('--w', `${el.dataset.w}%`))
}
