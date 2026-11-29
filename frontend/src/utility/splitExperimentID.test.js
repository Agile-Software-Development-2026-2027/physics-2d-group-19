import { describe, expect, it } from 'vitest'
import { parseAndValidateExperimentIds } from './splitExperimentID.js'

describe('parseAndValidateExperimentIds', () => {
  it('parses single IDs, inclusive ranges, and deduplicates summary', () => {
    const res = parseAndValidateExperimentIds('466-470, 468, 475')
    expect(res.invalidTokens).toEqual([])
    expect(res.overLimit).toBe(false)
    expect(res.ids).toEqual([466, 467, 468, 469, 470, 475])
    expect(res.summary).toBe('6 experiments will be created: 466–470, 475')
  })

  it('flags inverted ranges and non-numeric tokens as invalid', () => {
    const res = parseAndValidateExperimentIds('480-466, abc, -5')
    expect(res.ids).toEqual([])
    expect(res.invalidTokens).toEqual(['480-466', 'abc', '-5'])
    expect(res.summary).toBe('')
  })

  it('rejects ranges exceeding the 100 limit immediately without hanging', () => {
    const res = parseAndValidateExperimentIds('1-5000000')
    expect(res.overLimit).toBe(true)
    expect(res.ids).toEqual([])
    expect(res.summary).toMatch(/100/)
  })
})
