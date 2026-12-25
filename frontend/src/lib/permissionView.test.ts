import { describe, expect, it } from 'vitest'
import type { StaffAccount, StaffRole } from '../api/types'
import { byJob, lastManager, limitOf, limitProblem, noOneUnlimited, ownLoss, permissionName, reach } from './permissionView'

const role = (role_id: number, role_name: string, codes: string[]): StaffRole => ({ role_id, role_name, description: null, grants: codes.map((permission_code) => ({ permission_code, max_amount: null, updated_at: '2026-12-01T10:00:00+07:00' })) })
const person = (staff_id: number, roles: string[], is_active = true): StaffAccount => ({ staff_id, full_name: `N${staff_id}`, email: `n${staff_id}@san.vn`, is_active, roles })
const roles = [role(1, 'Administrator', ['PERMISSION_MANAGE', 'REFUND_APPROVE', 'AUDIT_VIEW']), role(2, 'Support', ['REFUND_APPROVE']), role(3, 'Second', ['PERMISSION_MANAGE'])]

describe('who is left', () => {
  it('keeps one active person who may change permissions', () => {
    const alone = [person(1, ['Administrator']), person(2, ['Administrator'], false)]
    expect(lastManager({ role: 'Administrator', code: 'PERMISSION_MANAGE' }, roles, alone)).toContain('Không làm được')
    expect(lastManager({ role: 'Administrator', staff_id: 1 }, roles, alone)).toContain('Không làm được')
    expect(lastManager({ role: 'Administrator', code: 'AUDIT_VIEW' }, roles, alone)).toBeNull()
    const two = [...alone, person(3, ['Administrator'])]
    expect(lastManager({ role: 'Administrator', staff_id: 1 }, roles, two)).toBeNull()
    expect(lastManager({ role: 'Administrator', code: 'PERMISSION_MANAGE' }, roles, two)).toContain('Không làm được')
    expect(lastManager({ role: 'Administrator', code: 'PERMISSION_MANAGE' }, roles, [...two, person(4, ['Second'])])).toBeNull()
  })
  it('warns only about what is really lost', () => {
    const people = [person(1, ['Administrator', 'Support']), person(2, ['Administrator'])]
    expect(ownLoss({ role: 'Administrator', code: 'PERMISSION_MANAGE' }, 1, roles, people)).toBe('Bạn sẽ mất quyền này ngay và không tự cấp lại được.')
    expect(ownLoss({ role: 'Administrator', code: 'AUDIT_VIEW' }, 1, roles, people)).toBe('Bạn sẽ mất quyền này ngay.')
    expect(ownLoss({ role: 'Administrator', code: 'REFUND_APPROVE' }, 1, roles, people)).toBeNull()
    expect([ownLoss({ role: 'Support', staff_id: 1 }, 1, roles, people), ownLoss({ role: 'Administrator', staff_id: 2 }, 1, roles, people)]).toEqual([null, null])
    expect(ownLoss({ role: 'Administrator', staff_id: 1 }, 1, roles, people)).toContain('không tự cấp lại được')
  })
  it('warns when nobody without a limit is left for larger refunds', () => {
    const limited = [roles[0], { ...roles[1], grants: [{ ...roles[1].grants[0], max_amount: 500000 }] }]
    const people = [person(1, ['Administrator']), person(2, ['Support'])]
    const warned = (c: Parameters<typeof noOneUnlimited>[0], r = limited, a = people) => noOneUnlimited(c, r, a) !== null
    expect(warned({ role: 'Administrator', code: 'REFUND_APPROVE' })).toBe(true)
    expect(warned({ role: 'Administrator', limit: 1000000 })).toBe(true)
    expect(warned({ role: 'Administrator', staff_id: 1 })).toBe(true)
    expect(warned({ role: 'Administrator', staff_id: 1 }, limited, [...people, person(3, ['Administrator'])])).toBe(false)
    expect([warned({ role: 'Support', code: 'REFUND_APPROVE' }), warned({ role: 'Administrator', limit: null }), warned({ role: 'Administrator', code: 'AUDIT_VIEW' })]).toEqual([false, false, false])
    expect(warned({ role: 'Administrator', code: 'REFUND_APPROVE' }, roles, people)).toBe(false)
  })
  it('groups the permissions by job and keeps an unknown one', () => {
    const p = (permission_code: string) => ({ permission_code, description: null })
    expect(byJob(['NEW_THING', 'AUDIT_VIEW', 'PRODUCT_REVIEW'].map(p)).map((g) => [g.job, ...g.items.map((i) => i.permission_code)])).toEqual([['Xét duyệt', 'PRODUCT_REVIEW'], ['Quản lý', 'AUDIT_VIEW'], ['Khác', 'NEW_THING']])
  })
  it('counts the active people a change reaches', () => {
    const people = [person(1, ['Administrator', 'Support']), person(2, ['Support']), person(3, ['Support'], false)]
    expect(reach('Support', 'REFUND_APPROVE', people, roles, true)).toBe('Áp dụng cho 2 người đang hoạt động có vai trò này; 1 người trong số đó vẫn giữ quyền nhờ vai trò khác.')
    expect(reach('Second', 'AUDIT_VIEW', people, roles, false)).toContain('chưa có ai')
  })
})

describe('the limit', () => {
  it('never reads an empty amount as unlimited', () => {
    expect([limitProblem({ kind: null, amount: '' }), limitProblem({ kind: 'max', amount: '' }), limitProblem({ kind: 'max', amount: '0' })].every(Boolean)).toBe(true)
    expect([limitProblem({ kind: 'none', amount: '5' }), limitOf({ kind: 'none', amount: '5' }), limitOf({ kind: 'max', amount: '500000' })]).toEqual([null, null, 500000])
  })
  it('names an unknown permission by its description, never by its code', () => {
    expect(permissionName({ permission_code: 'NEW_THING', description: 'Làm việc mới' })).toBe('Làm việc mới')
  })
})
