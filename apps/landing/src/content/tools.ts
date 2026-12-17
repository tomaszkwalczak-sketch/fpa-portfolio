// The four tools: the ONE place that says which are live and which are in progress.
// To switch a tool to live, change its 'status' from 'soon' to 'live' (one line). That alone turns on its pill, its button and its link,
// removes the dimming of its tile, its hero preview and its node and lines in the "How it fits" diagram, and drops the "In progress" tags.
// Title, copy, address and button text are values here too, if they need to change. Nothing else in the code knows the status.
import type { PreviewKind } from '../previews'
import { REPORT_PAGE } from './report'

export type ToolStatus = 'live' | 'soon'

export interface Tool {
  id: PreviewKind // which drawn preview, and which node of the diagram
  title: string
  description: string
  status: ToolStatus
  href: string // where the button goes once the tool is live (a tool that is not live has no link)
  openLabel: string // the button text once live
}

export const TOOLS: Tool[] = [
  {
    id: 'report',
    title: 'Management report',
    description:
      'Track and plan cash, follow budget realisation and review the forecast versions built in Forecast Studio, all on one synthetic SaaS company.',
    status: 'live',
    // the report's own page on this site (src/content/report.ts has the public Publish-to-web address it embeds)
    href: REPORT_PAGE,
    openLabel: 'Open report ↗',
  },
  {
    id: 'studio',
    title: 'Forecast Studio',
    description:
      'Build forecasts fast: statistical baseline models, built-in drivers, scenarios, cash and capex, covenant risk tracking. Publish a forecast and it flows into the report.',
    status: 'live',
    href: '/forecast/', // relative, so it works on every address of the site
    openLabel: 'Open Forecast Studio ↗',
  },
  {
    id: 'invoice',
    title: 'AI Invoice Studio',
    description: 'Upload an invoice, let AI extract and code it, review, post and reverse. Ledger with history included.',
    status: 'soon',
    href: '/invoices/',
    openLabel: 'Open AI Invoice Studio ↗',
  },
  {
    id: 'reconciliation',
    title: 'Bank reconciliation',
    description: 'Excel 365 workbook, no macros. Power Query fuzzy matching between bank statement and ledger.',
    status: 'soon',
    href: '',
    openLabel: 'Download the workbook ↗',
  },
]

export const isLive = (tool: Tool) => tool.status === 'live'
