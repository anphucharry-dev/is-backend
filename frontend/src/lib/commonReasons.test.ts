import { expect, it } from 'vitest'
import { APPLICATION_REASONS, CASE_REASONS, LIFT_REASONS, MEASURE_REASONS, PAPER_REASONS, REJECT_MEASURE_REASONS, RESTORE_REASONS, SUSPEND_REASONS, VERSION_REASONS } from './commonReasons'
import { LIMITS, tooShort } from './limits'

it('offers three or four reasons that can be sent as they are', () => {
  for (const list of [...Object.values(APPLICATION_REASONS), ...Object.values(VERSION_REASONS), PAPER_REASONS, SUSPEND_REASONS, RESTORE_REASONS, MEASURE_REASONS, REJECT_MEASURE_REASONS, LIFT_REASONS]) {
    expect(list.length).toBeGreaterThanOrEqual(3)
    expect(list.length).toBeLessThanOrEqual(4)
    for (const r of list) expect(tooShort(r, LIMITS.staff_reason, 'x')).toBeNull()
  }
  for (const [action, list] of Object.entries(CASE_REASONS)) for (const r of list) expect(tooShort(r, action.startsWith('resolve') ? LIMITS.resolution : LIMITS.staff_reason, 'x')).toBeNull()
})
