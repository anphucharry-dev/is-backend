import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, messageOf } from '../api/client'
import { useStaffAccounts, useStaffApi, useStaffMe, useStaffPermissions, useStaffRoles } from '../api/staff'
import type { StaffAccount, StaffPermission, StaffRole } from '../api/types'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { Pager } from '../components/Pager'
import { ReasonField } from '../components/ReasonField'
import { QueriesState } from '../components/States'
import { useToast } from '../components/Toast'
import { ROLE_REASONS } from '../lib/commonReasons'
import { focusResult } from '../lib/focusResult'
import { vnd } from '../lib/format'
import { roleName } from '../lib/labels'
import { LIMITS, tooShort } from '../lib/limits'
import { activeIn, AT_ONCE, byJob, choiceOf, lastManager, LIMITED, limitOf, limitProblem, limitText, noOneUnlimited, ownLoss, permissionName, reach } from '../lib/permissionView'
import { PAGE_SIZE, pageOf, useAddress } from '../lib/useAddress'

type Known = { roles: StaffRole[]; accounts: StaffAccount[]; me: number }

/** Which role may do what, and who has which role (UC17). */
export function Permissions() {
  const { one, set } = useAddress()
  const part = one('muc', ['vai-tro', 'nhan-vien'])
  const roles = useStaffRoles()
  const permissions = useStaffPermissions()
  const accounts = useStaffAccounts()
  const me = useStaffMe().data?.staff_id
  const known = roles.data && accounts.data && me !== undefined ? { roles: roles.data, accounts: accounts.data, me } : null
  return (
    <div className="wrap">
      <h1>Phân quyền</h1>
      <div className="seg" role="group" aria-label="Chọn phần">
        {([['vai-tro', 'Vai trò'], ['nhan-vien', 'Nhân viên']] as const).map(([slug, label]) => (
          <button key={slug} type="button" className={part === slug ? 'on' : ''} aria-pressed={part === slug} onClick={() => set({ muc: slug === 'vai-tro' ? null : slug })}>{label}</button>
        ))}
      </div>
      <QueriesState qs={[roles, permissions, accounts]} />
      {known && permissions.data && (part === 'vai-tro' ? <Roles known={known} permissions={permissions.data} /> : <People known={known} />)}
    </div>
  )
}

/** Sends one change. Whatever goes wrong, roles and accounts are read again before the dialog, which keeps its text, says so. */
function useChange(done: string, onDone: () => void, onStale?: (roles: StaffRole[] | undefined) => void) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const roles = useStaffRoles()
  const accounts = useStaffAccounts()
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: 'POST' | 'PUT'; body: object }) => call(path, { method, json: body }),
    onSuccess: async () => {
      await Promise.all([queries.invalidateQueries({ queryKey: ['staff', 'roles'] }), queries.invalidateQueries({ queryKey: ['staff', 'accounts'] })])
      toast(done)
      onDone()
      focusResult('.admin-main h1')
    },
    onError: async (e) => {
      const [fresh] = await Promise.all([roles.refetch(), accounts.refetch()])
      if (e instanceof ApiError && e.code === 'STALE_VERSION') onStale?.(fresh.data)
    },
  })
}

const isStale = (e: unknown) => e instanceof ApiError && e.code === 'STALE_VERSION'

type Change = { kind: 'grant' | 'limit' | 'revoke'; permission: StaffPermission }
const CHANGE = {
  grant: { label: 'Cấp quyền', done: 'Đã cấp quyền.' },
  limit: { label: 'Đổi hạn mức', done: 'Đã đổi hạn mức.' },
  revoke: { label: 'Thu hồi quyền', done: 'Đã thu hồi quyền.' },
} as const

function Roles({ known, permissions }: { known: Known; permissions: StaffPermission[] }) {
  const { params, set } = useAddress()
  const [change, setChange] = useState<Change | null>(null)
  const role = known.roles.find((r) => String(r.role_id) === params.get('vai-tro')) ?? known.roles[0]
  if (!role) return <p className="muted">Chưa có vai trò nào.</p>
  const grantOf = (code: string) => role.grants.find((g) => g.permission_code === code)
  const held = permissions.filter((p) => grantOf(p.permission_code))
  const free = permissions.filter((p) => !grantOf(p.permission_code))
  return (
    <section aria-label="Vai trò">
      <label className="inline-field role-pick">
        Vai trò{' '}
        <select value={role.role_id} onChange={(e) => set({ 'vai-tro': e.target.value })}>
          {known.roles.map((r) => <option key={r.role_id} value={r.role_id}>{roleName(r.role_name)}</option>)}
        </select>
      </label>
      <p>{activeIn(role.role_name, known.accounts).length} người đang hoạt động có vai trò này.</p>
      <section className="panel">
        <h2>Quyền đang có</h2>
        {held.length === 0 ? <p className="muted">Vai trò này chưa có quyền nào.</p> : (
          byJob(held).map(({ job, items }) => <div key={job}><h3>{job}</h3><ul className="plain rights">
            {items.map((p) => {
              const closed = lastManager({ role: role.role_name, code: p.permission_code }, known.roles, known.accounts)
              const why = `why-${p.permission_code}`
              return (
                <li key={p.permission_code}>
                  <div><Named p={p} />{p.permission_code === LIMITED && <span className="muted block">Hạn mức: {limitText(grantOf(LIMITED)!.max_amount)}</span>}<WhyClosed id={why} reason={closed} /></div>
                  <div className="row-actions">
                    {p.permission_code === LIMITED && <button type="button" className="btn btn-ghost" onClick={() => setChange({ kind: 'limit', permission: p })}>Đổi hạn mức</button>}
                    <button type="button" className="btn btn-ghost" disabled={!!closed} aria-describedby={closed ? why : undefined} onClick={() => setChange({ kind: 'revoke', permission: p })}>Thu hồi quyền<span className="sr-only">: {permissionName(p)}</span></button>
                  </div>
                </li>
              )
            })}
          </ul></div>)
        )}
      </section>
      <section className="panel">
        <h2>Quyền chưa có</h2>
        {free.length === 0 ? <p className="muted">Vai trò này đã có mọi quyền.</p> : (
          byJob(free).map(({ job, items }) => <div key={job}><h3>{job}</h3><ul className="plain rights">
            {items.map((p) => (
              <li key={p.permission_code}>
                <div><Named p={p} /></div>
                <div className="row-actions"><button type="button" className="btn btn-ghost" onClick={() => setChange({ kind: 'grant', permission: p })}>Cấp quyền<span className="sr-only">: {permissionName(p)}</span></button></div>
              </li>
            ))}
          </ul></div>)
        )}
      </section>
      {change && <GrantDialog key={`${role.role_id} ${change.kind} ${change.permission.permission_code}`} role={role} change={change} known={known} onClose={() => setChange(null)} />}
    </section>
  )
}

const Named = ({ p }: { p: StaffPermission }) => <><b>{permissionName(p)}</b><span className="muted block code">{p.permission_code}</span></>

function GrantDialog({ role, change: { kind, permission }, known, onClose }: { role: StaffRole; change: Change; known: Known; onClose: () => void }) {
  const code = permission.permission_code
  const grant = role.grants.find((g) => g.permission_code === code)
  // The version this person has seen: it moves only when they are told that somebody else changed it.
  const [seen, setSeen] = useState(grant?.updated_at ?? null)
  const [limit, setLimit] = useState(() => choiceOf(kind === 'limit' ? grant?.max_amount : undefined))
  const [reason, setReason] = useState('')
  const { label, done } = CHANGE[kind]
  const send = useChange(done, onClose, (roles) => setSeen(roles?.find((r) => r.role_id === role.role_id)?.grants.find((g) => g.permission_code === code)?.updated_at ?? null))
  const limited = code === LIMITED && kind !== 'revoke'
  const taken = { role: role.role_name, code }
  const own = kind === 'revoke' ? ownLoss(taken, known.me, known.roles, known.accounts) : null
  const waits = kind === 'revoke' ? code === LIMITED && noOneUnlimited(taken, known.roles, known.accounts)
    : kind === 'limit' && !limitProblem(limit) && noOneUnlimited({ role: role.role_name, limit: limitOf(limit) }, known.roles, known.accounts)
  const stop = send.isPending ? null
    : kind === 'grant' && grant ? 'Vai trò này đã có quyền này.'
      : kind !== 'grant' && !grant ? 'Quyền này đã bị thu hồi khỏi vai trò.'
        : (kind === 'revoke' && lastManager(taken, known.roles, known.accounts)) || (limited && limitProblem(limit))
          || (kind === 'limit' && limitOf(limit) === grant!.max_amount ? 'Hạn mức chưa thay đổi.' : null) || tooShort(reason, LIMITS.staff_reason, 'Lý do')
  const submit = () => {
    const path = `/staff/roles/${role.role_id}/permissions/${code}`
    if (kind === 'revoke') send.mutate({ path: `${path}/revoke`, method: 'POST', body: { reason: reason.trim(), expected_updated_at: seen } })
    else send.mutate({ path, method: 'PUT', body: { max_amount: limited ? limitOf(limit) : null, reason: reason.trim(), expected_updated_at: seen } })
  }
  return (
    <ConfirmDialog title={`${label}?`} action={label} danger={kind === 'revoke'} pending={send.isPending} stop={stop} error={send.isError && !isStale(send.error) ? messageOf(send.error) : null} onConfirm={submit} onClose={onClose}>
      <p><b>{permissionName(permission)}</b> · {roleName(role.role_name)}</p>
      {isStale(send.error) && <p className="flag flag-warn" role="alert">Người khác vừa sửa quyền này, đây là bản mới nhất.</p>}
      {code === LIMITED && grant && <p>Hạn mức hiện tại: {limitText(grant.max_amount)}.</p>}
      {limited && (
        <fieldset className="pick">
          <legend>Hạn mức mỗi khoản hoàn</legend>
          <label className={limit.kind === 'none' ? 'on' : ''}><input type="radio" name="limit" checked={limit.kind === 'none'} onChange={() => setLimit({ ...limit, kind: 'none' })} /><span>Không giới hạn</span></label>
          <label className={limit.kind === 'max' ? 'on' : ''}><input type="radio" name="limit" checked={limit.kind === 'max'} onChange={() => setLimit({ ...limit, kind: 'max' })} /><span>Tối đa</span></label>
          {limit.kind === 'max' && (
            <div className="field">
              <label htmlFor="limit-amount">Số tiền tối đa (đồng)</label>
              <input id="limit-amount" inputMode="numeric" value={limit.amount} onChange={(e) => setLimit({ kind: 'max', amount: e.target.value.replace(/\D/g, '').slice(0, 12) })} aria-describedby="limit-hint" />
              <small className="muted" id="limit-hint">{limit.amount ? vnd(Number(limit.amount)) : 'Khoản lớn hơn số này do người không bị giới hạn quyết định.'}</small>
            </div>
          )}
        </fieldset>
      )}
      <p>{reach(role.role_name, code, known.accounts, known.roles, kind === 'revoke')} {AT_ONCE}</p>
      {own && <p className="flag flag-bad">{own}</p>}
      {waits && <p className="flag flag-warn">{waits}</p>}
      <ReasonField id="grant-reason" label="Lý do (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={ROLE_REASONS} />
    </ConfirmDialog>
  )
}

function People({ known }: { known: Known }) {
  const { page, setPage } = useAddress()
  const [asking, setAsking] = useState<{ staff_id: number; remove: StaffRole | null } | null>(null)
  const { at, rows } = pageOf(known.accounts, page)
  const person = asking && known.accounts.find((a) => a.staff_id === asking.staff_id)
  return (
    <section aria-label="Nhân viên">
      <p className="muted">Tài khoản nhân viên được tạo bằng dòng lệnh trên máy chủ, không tạo ở trang này.</p>
      <ul className="plain">
        {rows.map((a) => {
          const own = known.roles.filter((r) => a.roles.includes(r.role_name))
          return (
            <li key={a.staff_id} className="panel person">
              <div><b>{a.full_name}</b>{a.staff_id === known.me && ' (bạn)'}<span className="muted"> · {a.is_active ? 'Đang hoạt động' : 'Đã ngừng hoạt động'}</span><span className="muted block">{a.email}</span></div>
              {own.length === 0 ? <p className="muted">Chưa có vai trò nào.</p> : (
                <ul className="plain rights">
                  {own.map((r) => {
                    const closed = lastManager({ role: r.role_name, staff_id: a.staff_id }, known.roles, known.accounts)
                    const why = `why-${a.staff_id}-${r.role_id}`
                    return (
                      <li key={r.role_id}>
                        <div>{roleName(r.role_name)}<WhyClosed id={why} reason={closed} /></div>
                        <div className="row-actions"><button type="button" className="btn btn-ghost" disabled={!!closed} aria-describedby={closed ? why : undefined} onClick={() => setAsking({ staff_id: a.staff_id, remove: r })}>Gỡ vai trò<span className="sr-only">: {roleName(r.role_name)}</span></button></div>
                      </li>
                    )
                  })}
                </ul>
              )}
              {own.length < known.roles.length && <div className="row-actions"><button type="button" className="btn btn-ghost" onClick={() => setAsking({ staff_id: a.staff_id, remove: null })}>Thêm vai trò<span className="sr-only"> cho {a.full_name}</span></button></div>}
            </li>
          )
        })}
      </ul>
      <Pager page={at} pageSize={PAGE_SIZE} total={known.accounts.length} onPage={setPage} />
      {asking && person && <RoleDialog key={`${person.staff_id} ${asking.remove?.role_id}`} person={person} remove={asking.remove} known={known} onClose={() => setAsking(null)} />}
    </section>
  )
}

function RoleDialog({ person, remove, known, onClose }: { person: StaffAccount; remove: StaffRole | null; known: Known; onClose: () => void }) {
  const [chosen, setChosen] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const send = useChange(remove ? 'Đã gỡ vai trò.' : 'Đã thêm vai trò.', onClose)
  const free = known.roles.filter((r) => !person.roles.includes(r.role_name))
  const role = remove ?? known.roles.find((r) => r.role_id === chosen)
  const has = !!role && person.roles.includes(role.role_name)
  const taken = remove && { role: remove.role_name, staff_id: person.staff_id }
  const own = taken && ownLoss(taken, known.me, known.roles, known.accounts)
  const waits = taken && noOneUnlimited(taken, known.roles, known.accounts)
  const stop = send.isPending ? null
    : !role ? 'Chọn một vai trò.'
      : remove && !has ? 'Người này không còn vai trò này.'
        : !remove && has ? 'Người này đã có vai trò này.'
          : (taken && lastManager(taken, known.roles, known.accounts)) || tooShort(reason, LIMITS.staff_reason, 'Lý do')
  const label = remove ? 'Gỡ vai trò' : 'Thêm vai trò'
  return (
    <ConfirmDialog title={`${label}?`} action={label} danger={!!remove} pending={send.isPending} stop={stop} error={send.isError ? messageOf(send.error) : null} onClose={onClose}
      onConfirm={() => send.mutate({ path: `/staff/accounts/${person.staff_id}/roles/${role!.role_id}${remove ? '/remove' : ''}`, method: 'POST', body: { reason: reason.trim() } })}>
      <p><b>{person.full_name}</b>{remove && ` · ${roleName(remove.role_name)}`}</p>
      {!remove && (
        <fieldset className="pick">
          <legend>Vai trò</legend>
          {free.map((r) => <label key={r.role_id} className={chosen === r.role_id ? 'on' : ''}><input type="radio" name="role" checked={chosen === r.role_id} onChange={() => setChosen(r.role_id)} /><span>{roleName(r.role_name)}</span></label>)}
        </fieldset>
      )}
      <p>{person.is_active ? `Áp dụng cho 1 người đang hoạt động. ${AT_ONCE}` : 'Tài khoản này đã ngừng hoạt động, nên chưa có tác dụng với ai.'}</p>
      {own && <p className="flag flag-bad">{own}</p>}
      {waits && <p className="flag flag-warn">{waits}</p>}
      <ReasonField id="role-reason" label="Lý do (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={ROLE_REASONS} />
    </ConfirmDialog>
  )
}
