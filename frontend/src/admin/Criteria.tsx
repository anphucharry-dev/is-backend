import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, messageOf } from '../api/client'
import { useCategories } from '../api/hooks'
import { useCriteriaItems, useCriteriaPapers, useRequiredPapers, useStaffApi } from '../api/staff'
import type { CategoryOut, CriteriaItem, CriteriaPaper, RequiredPaper } from '../api/types'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { ReasonField } from '../components/ReasonField'
import { QueriesState, QueryState } from '../components/States'
import { useToast } from '../components/Toast'
import { CRITERIA_REASONS } from '../lib/commonReasons'
import { focusResult } from '../lib/focusResult'
import { changed, impactLines, impactOf, itemEffects, itemFacts, ITEMS_NOTE, NEEDS, paperFacts, PAPERS_NOTE, sellerNeed, SHOP_PAPERS_NOTE, type Impact, type ItemFields, type Need } from '../lib/criteriaView'
import { LIMITS, tooShort } from '../lib/limits'
import { useAddress } from '../lib/useAddress'

const PARTS = [['giay-to', 'Loại giấy tờ'], ['nhom-hang', 'Giấy tờ theo nhóm hàng'], ['nguyen-lieu', 'Nguyên liệu cần tránh']] as const

/** What a review asks for, and what buyers can avoid (UC17). */
export function Criteria() {
  const { one, set } = useAddress()
  const part = one('muc', PARTS.map(([slug]) => slug))
  return (
    <div className="wrap">
      <h1>Tiêu chí duyệt</h1>
      <div className="seg seg-wrap" role="group" aria-label="Chọn phần">
        {PARTS.map(([slug, label]) => <button key={slug} type="button" className={part === slug ? 'on' : ''} aria-pressed={part === slug} onClick={() => set({ muc: slug === 'giay-to' ? null : slug })}>{label}</button>)}
      </div>
      <p>{part === 'nguyen-lieu' ? ITEMS_NOTE : PAPERS_NOTE}</p>
      {part === 'giay-to' ? <Papers /> : part === 'nhom-hang' ? <Needs /> : <Items />}
    </div>
  )
}

const isStale = (e: unknown) => e instanceof ApiError && e.code === 'STALE_VERSION'
const Stale = () => <p className="flag flag-warn" role="alert">Người khác vừa sửa mục này, đây là bản mới nhất.</p>

/** Sends one change. The lists are read again whatever the answer is; `refetch` brings the version the next try must name. */
function useChange<T>(done: string, onDone: () => void, refetch?: () => Promise<{ data?: T }>, onStale?: (fresh: T | undefined) => void) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: 'POST' | 'PUT'; body: object }) => call(`/staff/criteria${path}`, { method, json: body }),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: ['staff', 'criteria'] })
      // Forms of sellers and the filter of buyers keep these for a day.
      for (const key of ['avoid-items', 'document-types', 'products']) queries.invalidateQueries({ queryKey: [key] })
      toast(done)
      onDone()
      focusResult('.admin-main h1')
    },
    onError: async (e) => {
      // The question about the numbers comes with a new button in the same place: a slow double click must not answer it.
      const [fresh] = await Promise.all([refetch?.(), impactOf(e) && new Promise((r) => setTimeout(r, 400))])
      if (isStale(e)) onStale?.(fresh?.data)
    },
  })
}

function Papers() {
  const papers = useCriteriaPapers()
  const [asking, setAsking] = useState<{ paper: CriteriaPaper | null } | null>(null)
  return (
    <section aria-label="Loại giấy tờ">
      <QueryState q={papers} />
      {papers.data && <div className="row-actions"><button type="button" className="btn btn-primary" onClick={() => setAsking({ paper: null })}>Thêm loại giấy tờ</button></div>}
      {papers.data && ([['SELLER', 'Giấy tờ của người bán'], ['PRODUCT', 'Giấy tờ của sản phẩm']] as const).map(([kind, title]) => {
        const rows = papers.data!.filter((t) => t.applies_to === kind)
        return (
          <section key={kind} className="panel">
            <h2>{title}</h2>
            {kind === 'SELLER' && <p>{SHOP_PAPERS_NOTE}</p>}
            {rows.length === 0 ? <p className="muted">Chưa có loại nào.</p> : (
              <ul className="plain rights">
                {rows.map((t) => (
                  <li key={t.doc_type_id}>
                    <div><b>{t.type_name}</b><span className="muted block">{paperFacts(t)}</span></div>
                    <div className="row-actions"><button type="button" className="btn btn-ghost" onClick={() => setAsking({ paper: t })}>Sửa<span className="sr-only">: {t.type_name}</span></button></div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )
      })}
      {asking && <PaperDialog key={asking.paper?.doc_type_id ?? 'new'} opened={asking.paper} onClose={() => setAsking(null)} />}
    </section>
  )
}

function PaperDialog({ opened, onClose }: { opened: CriteriaPaper | null; onClose: () => void }) {
  const papers = useCriteriaPapers()
  // The version this person has seen: it moves only when they are told that somebody else changed it.
  const [seen, setSeen] = useState(opened)
  const [name, setName] = useState(opened?.type_name ?? '')
  const [kind, setKind] = useState(opened?.applies_to ?? null)
  const [need, setNeed] = useState<Need>((opened?.seller_requirement as Need) ?? 'NONE')
  const [expiry, setExpiry] = useState(opened?.has_expiry ?? false)
  const [reason, setReason] = useState('')
  const label = opened ? 'Lưu loại giấy tờ' : 'Thêm loại giấy tờ'
  const send = useChange(opened ? 'Đã lưu loại giấy tờ.' : 'Đã thêm loại giấy tờ.', onClose, papers.refetch, (fresh) => setSeen(fresh?.find((t) => t.doc_type_id === opened?.doc_type_id) ?? seen))
  const body = { type_name: name.trim(), seller_requirement: kind === 'SELLER' ? need : 'NONE', has_expiry: expiry, reason: reason.trim() }
  const same = seen && body.type_name === seen.type_name && body.seller_requirement === seen.seller_requirement && expiry === seen.has_expiry
  const stop = send.isPending ? null : !body.type_name ? 'Nhập tên loại giấy tờ.' : !kind ? 'Chọn giấy này của người bán hay của sản phẩm.' : same ? 'Chưa có gì thay đổi.' : tooShort(reason, LIMITS.staff_reason, 'Lý do')
  return (
    <ConfirmDialog title={opened ? 'Sửa loại giấy tờ' : 'Thêm loại giấy tờ'} action={label} pending={send.isPending} stop={stop} error={send.isError && !isStale(send.error) ? messageOf(send.error) : null} onClose={onClose}
      onConfirm={() => send.mutate(seen ? { path: `/document-types/${seen.doc_type_id}`, method: 'PUT', body: { ...body, expected_updated_at: seen.updated_at } } : { path: '/document-types', method: 'POST', body: { ...body, applies_to: kind } })}>
      {isStale(send.error) && seen && <><Stale /><p>Đang lưu: <b>{seen.type_name}</b> · {paperFacts(seen)}</p></>}
      <div className="field"><label htmlFor="paper-name">Tên loại giấy tờ</label><input id="paper-name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} /></div>
      {!opened && (
        <fieldset className="pick">
          <legend>Giấy này của ai?</legend>
          {([['SELLER', 'Người bán'], ['PRODUCT', 'Sản phẩm']] as const).map(([k, words]) => <label key={k} className={kind === k ? 'on' : ''}><input type="radio" name="paper-kind" checked={kind === k} onChange={() => setKind(k)} /><span>{words}</span></label>)}
        </fieldset>
      )}
      {kind === 'SELLER' && <div className="field"><label htmlFor="paper-need">Yêu cầu khi đăng ký bán</label><select id="paper-need" value={need} onChange={(e) => setNeed(e.target.value as Need)}>{NEEDS.map((n) => <option key={n} value={n}>{sellerNeed(n)}</option>)}</select></div>}
      {kind === 'PRODUCT' && !opened && <p className="muted">Sau khi thêm, chọn nhóm hàng cần giấy này ở phần “Giấy tờ theo nhóm hàng”.</p>}
      <label className="check"><input type="checkbox" checked={expiry} onChange={(e) => setExpiry(e.target.checked)} /> Có ngày hết hạn</label>
      <ReasonField id="paper-reason" label="Lý do (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={CRITERIA_REASONS} />
    </ConfirmDialog>
  )
}

type NeedChange = { kind: 'add' } | { kind: 'on' | 'off' | 'remove'; row: RequiredPaper }

function Needs() {
  const { params, set } = useAddress()
  const categories = useCategories()
  const category = categories.data?.find((c) => String(c.category_id) === params.get('nhom')) ?? categories.data?.[0]
  return (
    <section aria-label="Giấy tờ theo nhóm hàng">
      <QueryState q={categories} />
      {category && (
        <label className="inline-field role-pick">
          Nhóm hàng{' '}
          <select value={category.category_id} onChange={(e) => set({ nhom: e.target.value })}>{categories.data!.map((c) => <option key={c.category_id} value={c.category_id}>{c.category_name}</option>)}</select>
        </label>
      )}
      {category && <CategoryPapers key={category.category_id} category={category} />}
    </section>
  )
}

function CategoryPapers({ category }: { category: CategoryOut }) {
  const rows = useRequiredPapers(category.category_id)
  const papers = useCriteriaPapers()
  const [asking, setAsking] = useState<NeedChange | null>(null)
  const free = papers.data?.filter((t) => t.applies_to === 'PRODUCT' && !rows.data?.some((r) => r.doc_type_id === t.doc_type_id)) ?? []
  return (
    <section className="panel">
      <h2>{category.category_name}</h2>
      <QueriesState qs={[rows, papers]} />
      {rows.data && papers.data && (
        <>
          {rows.data.length === 0 ? <p className="muted">Nhóm hàng này chưa yêu cầu giấy tờ nào.</p> : (
            <ul className="plain rights">
              {rows.data.map((r) => {
                const change = r.is_mandatory ? 'off' : 'on'
                return (
                  <li key={r.doc_type_id}>
                    <div><b>{r.type_name}</b><span className="muted block">{r.is_mandatory ? 'Bắt buộc' : 'Không bắt buộc'}</span></div>
                    <div className="row-actions">
                      <button type="button" className="btn btn-ghost" onClick={() => setAsking({ kind: change, row: r })}>{NEED[change].label}<span className="sr-only">: {r.type_name}</span></button>
                      <button type="button" className="btn btn-ghost" onClick={() => setAsking({ kind: 'remove', row: r })}>{NEED.remove.label}<span className="sr-only">: {r.type_name}</span></button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          {free.length > 0 ? <div className="row-actions"><button type="button" className="btn btn-primary" onClick={() => setAsking({ kind: 'add' })}>Thêm giấy tờ</button></div>
            : <p className="muted">Nhóm hàng này đã có mọi loại giấy tờ của sản phẩm. Loại mới được thêm ở phần “Loại giấy tờ”.</p>}
        </>
      )}
      {asking && <NeedDialog key={asking.kind === 'add' ? 'add' : `${asking.kind} ${asking.row.doc_type_id}`} change={asking} category={category} free={free} onClose={() => setAsking(null)} />}
    </section>
  )
}

const NEED = {
  add: { label: 'Thêm giấy tờ', done: 'Đã thêm giấy tờ.' },
  on: { label: 'Chuyển thành bắt buộc', done: 'Đã chuyển thành bắt buộc.' },
  off: { label: 'Chuyển thành không bắt buộc', done: 'Đã chuyển thành không bắt buộc.' },
  remove: { label: 'Bỏ khỏi nhóm hàng', done: 'Đã bỏ giấy tờ khỏi nhóm hàng.' },
} as const
const MUST = 'Từ bây giờ sản phẩm của nhóm này chỉ được duyệt khi có giấy này còn hiệu lực, kể cả sản phẩm đang chờ duyệt.'
const MAY = 'Từ bây giờ sản phẩm của nhóm này không có giấy này vẫn được duyệt.'

function NeedDialog({ change, category, free, onClose }: { change: NeedChange; category: CategoryOut; free: CriteriaPaper[]; onClose: () => void }) {
  const list = useRequiredPapers(category.category_id)
  const row = change.kind === 'add' ? null : change.row
  const [chosen, setChosen] = useState(row?.doc_type_id ?? null)
  const [mandatory, setMandatory] = useState(change.kind === 'add' ? null : change.kind === 'on')
  const [seen, setSeen] = useState(row)
  const [reason, setReason] = useState('')
  const { label, done } = NEED[change.kind]
  const send = useChange(done, onClose, list.refetch, (fresh) => setSeen(fresh?.find((r) => r.doc_type_id === chosen) ?? null))
  const there = list.data?.find((r) => r.doc_type_id === chosen)
  const stop = send.isPending ? null
    : chosen === null ? 'Chọn một loại giấy tờ.'
      : change.kind === 'add' && there ? 'Nhóm hàng đã có giấy này.'
        : change.kind !== 'add' && !there ? 'Giấy này đã được bỏ khỏi nhóm hàng.'
          : change.kind === 'add' && mandatory === null ? 'Chọn bắt buộc hay không bắt buộc.'
            : (change.kind === 'on' || change.kind === 'off') && there!.is_mandatory === mandatory ? `Giấy này đã là ${mandatory ? 'bắt buộc' : 'không bắt buộc'}.`
              : tooShort(reason, LIMITS.staff_reason, 'Lý do')
  const submit = () => {
    const path = `/categories/${category.category_id}/required-documents/${chosen}`
    const body = { reason: reason.trim(), expected_updated_at: seen?.updated_at ?? null }
    if (change.kind === 'remove') send.mutate({ path: `${path}/remove`, method: 'POST', body })
    else send.mutate({ path, method: 'PUT', body: { ...body, is_mandatory: mandatory } })
  }
  return (
    <ConfirmDialog title={`${label}?`} action={label} danger={change.kind === 'remove'} pending={send.isPending} stop={stop} error={send.isError && !isStale(send.error) ? messageOf(send.error) : null} onConfirm={submit} onClose={onClose}>
      <p>{row && <><b>{row.type_name}</b> · </>}Nhóm hàng {category.category_name}</p>
      {isStale(send.error) && <Stale />}
      {!row && (
        <>
          <div className="field"><label htmlFor="need-type">Loại giấy tờ</label><select id="need-type" value={chosen ?? ''} onChange={(e) => setChosen(Number(e.target.value) || null)}><option value="">Chọn loại giấy tờ</option>{free.map((t) => <option key={t.doc_type_id} value={t.doc_type_id}>{t.type_name}</option>)}</select></div>
          <fieldset className="pick">
            <legend>Có bắt buộc không?</legend>
            {([[true, 'Bắt buộc'], [false, 'Không bắt buộc']] as const).map(([v, words]) => <label key={words} className={mandatory === v ? 'on' : ''}><input type="radio" name="need-must" checked={mandatory === v} onChange={() => setMandatory(v)} /><span>{words}</span></label>)}
          </fieldset>
        </>
      )}
      {change.kind === 'remove' ? <p>Từ bây giờ sản phẩm của nhóm này không được yêu cầu giấy này nữa. Giấy đã nộp vẫn còn.</p> : mandatory !== null && <p>{mandatory ? MUST : MAY}</p>}
      <ReasonField id="need-reason" label="Lý do (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={CRITERIA_REASONS} />
    </ConfirmDialog>
  )
}

type ItemChange = { kind: 'new' } | { kind: 'edit' | 'retire' | 'again'; item: CriteriaItem }

function Items() {
  const items = useCriteriaItems()
  const [asking, setAsking] = useState<ItemChange | null>(null)
  const row = (i: CriteriaItem) => (
    <li key={i.avoid_item_id}>
      <div><b>{i.item_name}</b><span className="muted block">{itemFacts(i)}</span></div>
      <div className="row-actions">
        {i.is_active && <button type="button" className="btn btn-ghost" onClick={() => setAsking({ kind: 'edit', item: i })}>Sửa<span className="sr-only">: {i.item_name}</span></button>}
        <button type="button" className="btn btn-ghost" onClick={() => setAsking({ kind: i.is_active ? 'retire' : 'again', item: i })}>{i.is_active ? 'Ngừng dùng' : 'Dùng lại'}<span className="sr-only">: {i.item_name}</span></button>
      </div>
    </li>
  )
  const used = items.data?.filter((i) => i.is_active) ?? []
  const retired = items.data?.filter((i) => !i.is_active) ?? []
  return (
    <section aria-label="Nguyên liệu cần tránh">
      <QueryState q={items} />
      {items.data && (
        <>
          <div className="row-actions"><button type="button" className="btn btn-primary" onClick={() => setAsking({ kind: 'new' })}>Thêm nguyên liệu</button></div>
          <section className="panel"><h2>Đang dùng</h2>{used.length ? <ul className="plain rights">{used.map(row)}</ul> : <p className="muted">Chưa có nguyên liệu nào.</p>}</section>
          {retired.length > 0 && <section className="panel"><h2>Đã ngừng dùng</h2><ul className="plain rights">{retired.map(row)}</ul></section>}
        </>
      )}
      {asking && <ItemDialog key={asking.kind === 'new' ? 'new' : `${asking.kind} ${asking.item.avoid_item_id}`} change={asking} onClose={() => setAsking(null)} />}
    </section>
  )
}

const ITEM = {
  new: { title: 'Thêm nguyên liệu', label: 'Thêm nguyên liệu', done: 'Đã thêm nguyên liệu.' },
  edit: { title: 'Sửa nguyên liệu', label: 'Lưu nguyên liệu', done: 'Đã lưu nguyên liệu.' },
  retire: { title: 'Ngừng dùng nguyên liệu?', label: 'Ngừng dùng', done: 'Đã ngừng dùng nguyên liệu.' },
  again: { title: 'Dùng lại nguyên liệu?', label: 'Dùng lại', done: 'Đã dùng lại nguyên liệu.' },
} as const

/** Two steps when products would leave a filter: the first request never confirms, and only the step that shows its numbers does. */
function ItemDialog({ change, onClose }: { change: ItemChange; onClose: () => void }) {
  const items = useCriteriaItems()
  const id = change.kind === 'new' ? null : change.item.avoid_item_id
  const before = change.kind === 'new' ? null : items.data?.find((i) => i.avoid_item_id === id) ?? change.item
  const [form, setForm] = useState<ItemFields>(() => change.kind === 'new' ? { item_name: '', is_animal_product: false, is_mandatory: false, is_active: true }
    : { item_name: change.item.item_name, is_animal_product: change.item.is_animal_product, is_mandatory: change.item.is_mandatory, is_active: change.kind !== 'retire' })
  const [reason, setReason] = useState('')
  const [impact, setImpact] = useState<Impact | null>(null)
  const { title, label, done } = ITEM[change.kind]
  const send = useChange(done, onClose, items.refetch)
  const typing = change.kind === 'new' || change.kind === 'edit'
  // Against what was opened, so an untouched field is not sent; retiring and using again send nothing but that.
  const after = { ...form, item_name: form.item_name.trim() }
  const diff = change.kind === 'new' ? after : typing ? changed(change.item, after) : { is_active: form.is_active }
  const result = before ? { ...before, ...diff } : after
  const stop = send.isPending ? null
    : !after.item_name ? 'Nhập tên nguyên liệu.'
      : before && Object.entries(diff).every(([k, v]) => before[k as keyof ItemFields] === v) ? (typing ? 'Chưa có gì thay đổi.' : before.is_active ? 'Nguyên liệu này đang được dùng.' : 'Nguyên liệu này đã ngừng dùng.')
        : tooShort(reason, LIMITS.staff_reason, 'Lý do')
  const submit = (confirmed: boolean) => {
    const body = { ...(change.kind === 'new' ? { item_name: after.item_name, is_animal_product: after.is_animal_product, is_mandatory: after.is_mandatory } : diff), reason: reason.trim(), ...(confirmed && { confirm_impact: true }) }
    send.mutate(id === null ? { path: '/avoid-items', method: 'POST', body } : { path: `/avoid-items/${id}`, method: 'PUT', body },
      { onError: (e) => setImpact(impactOf(e)) })
  }
  if (impact) {
    return (
      <ConfirmDialog key="impact" title={`${title.replace('?', '')} “${result.item_name}”: ảnh hưởng tới sản phẩm đã duyệt`} action="Vẫn áp dụng" pending={send.isPending} error={null} onConfirm={() => submit(true)} onClose={() => setImpact(null)}>
        <ul>{impactLines(impact, result.item_name, !!before?.is_active).map((l) => <li key={l}>{l}</li>)}</ul>
        <p>Thay đổi này không gỡ sản phẩm nào khỏi sàn: khi không lọc, người mua vẫn thấy như trước. Hiện chưa có gì thay đổi.</p>
      </ConfirmDialog>
    )
  }
  const effects = itemEffects(before, result)
  return (
    <ConfirmDialog key="form" title={title} action={label} pending={send.isPending} stop={stop} error={send.isError && !impactOf(send.error) ? messageOf(send.error) : null} onConfirm={() => submit(false)} onClose={onClose}>
      {typing ? (
        <>
          <div className="field"><label htmlFor="item-name">Tên nguyên liệu</label><input id="item-name" maxLength={50} value={form.item_name} onChange={(e) => setForm({ ...form, item_name: e.target.value })} /></div>
          <label className="check"><input type="checkbox" checked={form.is_animal_product} onChange={(e) => setForm({ ...form, is_animal_product: e.target.checked })} /> Có nguồn gốc động vật</label>
          <label className="check"><input type="checkbox" checked={form.is_mandatory} onChange={(e) => setForm({ ...form, is_mandatory: e.target.checked })} /> Người bán bắt buộc khai</label>
        </>
      ) : <p><b>{result.item_name}</b> · {itemFacts(result)}</p>}
      {effects.map((e) => <p key={e}>{e}</p>)}
      <ReasonField id="item-reason" label="Lý do (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={CRITERIA_REASONS} />
    </ConfirmDialog>
  )
}
