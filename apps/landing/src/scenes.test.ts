import { describe, expect, it } from 'vitest'
import { FAN, clamp, fanTransform, frameState, heroTransform } from './scenes'

describe('scenes', () => {
  it('clamps', () => {
    expect(clamp(-1)).toBe(0)
    expect(clamp(2)).toBe(1)
    expect(clamp(0.4)).toBe(0.4)
  })
  it('starts the fan at its resting tilt and straightens it as the page scrolls', () => {
    FAN.forEach((card, i) => {
      expect(fanTransform(i, 0)).toBe(`translateY(${card.drop}px) rotate(${card.rotate}deg)`)
      expect(fanTransform(i, 1)).toContain('rotate(0deg)')
    })
  })
  it('lifts the outer cards 40 px less than the inner ones (as in the mockup)', () => {
    expect(fanTransform(0, 1)).toBe('translateY(-90px) rotate(0deg)')
    expect(fanTransform(1, 1)).toBe('translateY(-160px) rotate(0deg)')
  })
  it('fades and shrinks the hero text', () => {
    expect(heroTransform(0)).toEqual({ opacity: '1', transform: 'translateY(0px) scale(1)' })
    expect(heroTransform(1).opacity).toBe('0')
    expect(heroTransform(1).transform).toBe('translateY(-60px) scale(0.94)')
  })
  it('grows the tour frame from 62% to full size as its layer rises and pins', () => {
    const vh = 900
    const before = frameState(vh, vh) // the layer still a screen below
    expect(before.scale).toBeCloseTo(0.62, 5)
    const mid = frameState(vh * 0.05, vh).scale
    expect(mid).toBeGreaterThan(0.62)
    expect(mid).toBeLessThan(1)
    const after = frameState(-vh * 0.5, vh) // half a screen into the layer
    expect(after.scale).toBeCloseTo(1, 5)
    expect(after.radius).toBeCloseTo(4, 5)
  })
  it('never makes the frame shrink as the page scrolls down', () => {
    const vh = 800
    let last = 0
    for (let top = vh * 1.2; top > -vh; top -= 25) {
      const { scale } = frameState(top, vh)
      expect(scale).toBeGreaterThanOrEqual(last)
      last = scale
    }
  })
})
