// Where the draft keeps the drivers of each scenario. Base: `drivers` (null = the default drivers). Upside and Downside:
// `overrides` (nothing = the preset of Base). A custom scenario always has drivers of its own.
import type { Drivers } from '../api/types'
import type { Draft } from './draft'

/** The drivers the draft itself stores for a scenario; null: none (the default drivers, or a preset of Base). */
export function storedDrivers(draft: Draft, scenario: string): Drivers | null {
  if (scenario === 'base') return draft.drivers ?? null
  if (scenario === 'up' || scenario === 'down') return draft.overrides[scenario] ?? null
  return draft.custom.find((c) => c.id === scenario)?.drivers ?? null
}

/** The part of the draft to change so that a scenario stores these drivers (null: stores nothing of its own). */
export function withDrivers(draft: Draft, scenario: string, drivers: Drivers | null): Partial<Draft> {
  if (scenario === 'base') return { drivers }
  if (scenario === 'up' || scenario === 'down') {
    const overrides = { ...draft.overrides }
    if (drivers) overrides[scenario] = drivers
    else delete overrides[scenario]
    return { overrides }
  }
  // a custom scenario always has drivers of its own
  return drivers ? { custom: draft.custom.map((c) => (c.id === scenario ? { ...c, drivers } : c)) } : {}
}
