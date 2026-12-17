import {
  IconAdjustmentsHorizontal,
  IconCash,
  IconChartDots,
  IconGitBranch,
  IconHome,
  IconSend,
  IconStack2,
  IconTable,
} from '@tabler/icons-react'

export interface PageDef {
  id: string
  path: string
  label: string
  icon: typeof IconHome
  /** The sentence the guided tour shows for this page. */
  tour?: string
  /** Built in this milestone (the others show a short "coming" page). */
  built: boolean
}

export const PAGES: PageDef[] = [
  { id: 'home', path: '/', label: 'Home', icon: IconHome, built: true },
  { id: 'baseline', path: '/baseline', label: 'Baseline', icon: IconChartDots, built: true, tour: 'Baseline: the statistical forecast, to check the drivers against.' },
  { id: 'drivers', path: '/drivers', label: 'Drivers', icon: IconAdjustmentsHorizontal, built: true, tour: 'Drivers: the business assumptions behind revenue, people and costs.' },
  { id: 'adjust', path: '/adjust', label: 'Adjust', icon: IconStack2, built: true, tour: 'Adjustments: one-off changes to a line and month, each with a reason.' },
  { id: 'scenarios', path: '/scenarios', label: 'Scenarios', icon: IconGitBranch, built: true, tour: 'Scenarios: Base, Upside and Downside side by side, and what separates any two of them.' },
  { id: 'cash', path: '/cash', label: 'Cash', icon: IconCash, built: true, tour: 'Cash: the month-by-month cash balance and the covenant tests.' },
  { id: 'pl', path: '/pl', label: 'P&L', icon: IconTable, built: true, tour: 'P&L: twelve months of actuals next to twelve months of forecast, with drill-down.' },
  { id: 'publish', path: '/publish', label: 'Publish', icon: IconSend, built: true, tour: 'Publish: checks, then the version goes to Power BI for others to see.' },
]

export const pageById = (id: string) => PAGES.find((p) => p.id === id)
