import type { Calc, Context, Drivers, Scenario } from '../api/types'

export interface TabProps {
  ctx: Context
  calc: Calc
  scenario: Scenario
  /** The drivers on screen: what the draft stores for the scenario, or what it is calculated with. */
  drivers: Drivers
  /** The default drivers (the last 12 months): the grey reference values. */
  defaults: Drivers
  /** Changes a copy of the drivers and stores it in the draft. */
  edit: (change: (d: Drivers) => void) => void
}
