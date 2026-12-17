// Small, round numbers shaped like the API's answers, for the unit tests only (nothing in the app imports this file).
import type { Calc, Context, Drivers, Scenario } from '../api/types'
import type { Draft } from '../app/draft'

const twelve = (v: number) => Array<number>(12).fill(v)

export function sampleDrivers(): Drivers {
  const region = () => ({
    method: 'runrate' as const,
    nb: 100_000,
    monthly: twelve(100_000),
    pipe: { created: twelve(400_000), win: 20, cycle: 3 },
    expA: 14,
    contrA: 2,
    churnA: 5,
    note: '',
  })
  return {
    regions: [region(), region()],
    deals: [],
    seasNB: twelve(1),
    prodMix: [60, 40],
    uplift: 3,
    usagePct: 4,
    psRate: 12_000,
    seasUtil: twelve(1),
    people: { depts: [{ hires: twelve(1), attrA: 10, cph: 9_000 }], merit: 4, commission: 7 },
    costs: { acc: {}, oneoffs: [] },
    capex: { pct: 1, perHire: 2_000, oneoffs: [] },
    fx: { start: 1.08, end: 1.08, naUsd: 100, hostUsd: 60 },
  }
}

export const sampleDraft = (over: Partial<Draft> = {}): Draft => ({
  drivers: null,
  overrides: {},
  custom: [],
  adjustments: [],
  acknowledgements: [],
  ui: { selected: 'base', stepsDone: [], bannerDismissed: false },
  methods: {},
  align: {},
  ...over,
})

/** Two regions, two products, one department; every number is chosen so that sums can be checked by hand. */
export function sampleAnswers(adjust = 0): { ctx: Context; calc: Calc; scenario: Scenario } {
  const bridge = (k: number) => ({
    open: twelve(1_000 * k),
    nb: twelve(100 * k),
    exp: twelve(20 * k),
    up: twelve(0),
    con: twelve(5 * k),
    churn: twelve(15 * k),
    close: twelve(1_100 * k),
  })
  const before = { '4010': twelve(1_000), '4020': twelve(100), '4030': twelve(200), '6010': twelve(300), '6020': twelve(50) }
  const pl = { ...before, '4010': twelve(1_000 + adjust), '6010': twelve(300 + adjust) }
  const revenue = twelve(1_300 + adjust)
  const ctx = {
    months: Array.from({ length: 12 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}-28`),
    openDeals: [],
    dims: {
      regions: ['North', 'South'],
      products: ['One', 'Two'],
      departments: [{ name: 'Sales', headcountNow: 10, payrollAccount: '6010' }],
      accounts: [
        { code: '4010', name: 'Subscription', kind: 'rev', function: null },
        { code: '4020', name: 'Usage', kind: 'rev', function: null },
        { code: '4030', name: 'Services', kind: 'rev', function: null },
        { code: '6010', name: 'Sales Payroll', kind: 'pay', function: 'S&M' },
        { code: '6020', name: 'Sales Commissions', kind: 'pay', function: 'S&M' },
      ],
    },
  } as unknown as Context
  const calc = {
    drivers: sampleDrivers(),
    detail: {
      pl,
      plBeforeAdjustments: before,
      arrBridge: bridge(3),
      arrBridgeByRegion: [bridge(1), bridge(2)],
      subscriptionByProduct: [twelve(600), twelve(400)],
      departments: [{ name: 'Sales', close: twelve(11), hires: twelve(1), leavers: twelve(0.5), costPerHead: twelve(30), payroll: twelve(300) }],
      headcountTotal: twelve(11),
    },
  } as unknown as Calc
  const scenario = { id: 'base', name: 'Base', series: { revenue, ebitda: twelve(900), arr: twelve(3_300), cash: twelve(5_000) } } as unknown as Scenario
  return { ctx, calc, scenario }
}
