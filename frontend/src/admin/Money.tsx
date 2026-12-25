import { useState } from 'react'
import { Link } from 'react-router-dom'
import { usePaymentBoard, useRefundBoard, useStaffMe } from '../api/staff'
import type { PaymentBoardItem, RefundBoardItem } from '../api/types'
import { useCaseAction } from '../api/useCaseAction'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { Pager } from '../components/Pager'
import { ReasonField } from '../components/ReasonField'
import { RefundCard } from '../components/RefundCard'
import { Empty, QueryState } from '../components/States'
import { casePath, moneyTitle } from '../lib/adminMenu'
import { CONFIRM_PAYMENT_REASONS, FAIL_PAYMENT_REASONS } from '../lib/commonReasons'
import { vnd, when } from '../lib/format'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { causeText, confirmEffect, failEffect, mayPayTwice, PAY_TWICE, REFUND_TABS, SOURCE } from '../lib/moneyView'
import { withoutCommon } from '../lib/reasons'
import { PAGE_SIZE, useAddress } from '../lib/useAddress'

const PARTS = [['hoan-tien', 'Hoàn tiền', 'REFUND_APPROVE'], ['doi-soat', 'Đối soát', 'PAYMENT_RECONCILE']] as const
const NONE = { todo: 'Không có khoản hoàn nào cần quyết định', moving: 'Không có khoản hoàn nào đang chuyển', done: 'Chưa có khoản hoàn nào xong', failed: 'Không có khoản hoàn nào bị lỗi' }

/** Refunds to decide, and payments whose answer from the gateway does not add up (UC15). */
export function Money() {
  const { params, set } = useAddress()
  const permissions = useStaffMe().data?.permissions ?? []
  const parts = PARTS.filter(([, , needs]) => permissions.includes(needs))
  const [part] = parts.find(([slug]) => slug === params.get('muc')) ?? parts[0]
  return (
    <div className="wrap">
      <h1>{moneyTitle(permissions)}</h1>
      {parts.length > 1 && (
        <div className="seg seg-wrap" role="group" aria-label="Chọn phần">
          {parts.map(([slug, label], i) => <button key={slug} type="button" className={part === slug ? 'on' : ''} aria-pressed={part === slug} onClick={() => set({ muc: i === 0 ? null : slug, 'trang-thai': null })}>{label}</button>)}
        </div>
      )}
      {part === 'hoan-tien' ? <Refunds permissions={permissions} /> : <Payments />}
    </div>
  )
}

/** Where a refund belongs. The sentence the system writes for its own refunds only repeats the source. */
function About({ r, permissions }: { r: RefundBoardItem; permissions: string[] }) {
  const complaint = r.complaint_id === null ? null : casePath({ kind: 'complaint', id: r.complaint_id }, permissions)
  return (
    <>
      <p>{r.product_names.join(', ')}</p>
      <p>{r.shop_name} · đơn #{r.shop_order_id}</p>
      <p>{SOURCE[r.source]}{r.tracking_code && <> {complaint ? <Link to={complaint}>{r.tracking_code}</Link> : r.tracking_code}</>}</p>
      {(r.source === 'COMPLAINT' || r.source === 'OTHER') && <p className="user-text">{r.reason}</p>}
    </>
  )
}

function Refunds({ permissions }: { permissions: string[] }) {
  const { one, set, page, setPage } = useAddress()
  const slug = one('trang-thai', REFUND_TABS.map((t) => t[0]))
  const tab = REFUND_TABS.find((t) => t[0] === slug)![1]
  const list = useRefundBoard(tab, page)
  const data = list.data
  return (
    <section aria-label="Hoàn tiền">
      <div className="seg seg-wrap" role="group" aria-label="Lọc theo trạng thái">
        {REFUND_TABS.map(([key, name, label], i) => (
          <button key={key} type="button" className={slug === key ? 'on' : ''} aria-pressed={slug === key} onClick={() => set({ 'trang-thai': i === 0 ? null : key })}>{label}{data && ` (${data.counts[name]})`}</button>
        ))}
      </div>
      {data && <p className="muted">Hạn mức duyệt của bạn: {data.viewer.refund_limit === null ? 'không giới hạn' : vnd(data.viewer.refund_limit)}.</p>}
      <QueryState q={list} />
      {data && data.items.length === 0 && <Empty title={NONE[tab]}>{data.total > 0 && <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button>}</Empty>}
      {data && data.items.length > 0 && (
        <ul className="plain money-list">{data.items.map((r) => <RefundCard key={r.refund_id} r={r} viewer={data.viewer}><About r={r} permissions={permissions} /></RefundCard>)}</ul>
      )}
      <Pager page={page} pageSize={PAGE_SIZE} total={data?.total ?? 0} onPage={setPage} />
    </section>
  )
}

const ANSWER = {
  CONFIRM_SUCCESS: { label: 'Tiền đã về', effect: confirmEffect, common: CONFIRM_PAYMENT_REASONS },
  MARK_FAILED: { label: 'Giao dịch không thành công', effect: failEffect, common: FAIL_PAYMENT_REASONS },
} as const
type Answer = keyof typeof ANSWER

function Payments() {
  const { page, setPage } = useAddress()
  const list = usePaymentBoard(page)
  const data = list.data
  return (
    <section aria-label="Đối soát">
      <p className="muted">Các giao dịch mà câu trả lời của cổng thanh toán không khớp. Tra giao dịch ở cổng trước, rồi chọn kết quả. Đơn đang chờ đối soát không bị tự hủy và vẫn giữ hàng trong kho. Hạn trả tiền 30 phút tính theo lúc cổng trả lời, không theo lúc bạn chọn.</p>
      <QueryState q={list} />
      {data && data.items.length === 0 && <Empty title="Không có giao dịch nào cần đối soát">{data.total > 0 && <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button>}</Empty>}
      {data && data.items.length > 0 && <ul className="plain money-list">{data.items.map((p) => <Payment key={p.txn_id} p={p} />)}</ul>}
      <Pager page={page} pageSize={PAGE_SIZE} total={data?.total ?? 0} onPage={setPage} />
    </section>
  )
}

function Payment({ p }: { p: PaymentBoardItem }) {
  const [asking, setAsking] = useState<Answer | null>(null)
  const [note, setNote] = useState('')
  const send = useCaseAction(() => `Đã ghi kết quả: ${asking ? ANSWER[asking].label.toLowerCase() : ''}.`, () => { setAsking(null); focusResult('.admin-main h1') })
  const blocked = p.if_confirmed.outcome === 'BLOCKED_ALREADY_PAID'
  const charge = p.txn_type === 'CHARGE'
  const words = (a: Answer) => ANSWER[a].label
  const ask = (a: Answer) => {
    if (asking !== a) setNote(withoutCommon(note, ANSWER[a === 'MARK_FAILED' ? 'CONFIRM_SUCCESS' : 'MARK_FAILED'].common))
    send.reset()
    setAsking(a)
  }
  const stop = asking && !send.isPending ? (asking === 'CONFIRM_SUCCESS' && blocked ? confirmEffect(p) : tooShort(note, LIMITS.refund_reason, 'Căn cứ')) : null
  const why = `pay-${p.txn_id}`
  return (
    <li className="refund-row">
      <div className="order-head"><b>{charge ? 'Người mua trả' : 'Chuyển tiền hoàn'} {vnd(p.amount)}</b>{p.is_simulated && <span className="status status-ended">Mô phỏng</span>}</div>
      <p>Đơn hàng #{p.order_id} · {p.shop_names.join(', ')}</p>
      <p className="muted">Gửi yêu cầu {when(p.requested_at)} · {p.confirmed_at ? `cổng trả lời ${when(p.confirmed_at)}` : 'chưa ghi được lúc cổng trả lời'}</p>
      <p className="muted code">Mã giao dịch: {p.request_ref}{p.gateway_ref && ` · mã của cổng: ${p.gateway_ref}`}</p>
      {p.causes.map((c) => <p key={c} className="flag flag-warn">{causeText(p, c)}</p>)}
      {mayPayTwice(p) && <p className="flag flag-bad">{PAY_TWICE}</p>}
      <dl className="facts">
        <dt>{words('CONFIRM_SUCCESS')}</dt><dd>{confirmEffect(p)}</dd>
        <dt>{words('MARK_FAILED')}</dt><dd>{failEffect(p)}</dd>
      </dl>
      <WhyClosed id={why} reason={blocked ? 'Đơn đã có một khoản thanh toán thành công khác, nên chỉ ghi được là không thành công.' : null} />
      <div className="row-actions">
        <button type="button" className="btn btn-primary" disabled={blocked || send.isPending} aria-describedby={blocked ? why : undefined} onClick={() => ask('CONFIRM_SUCCESS')}>{words('CONFIRM_SUCCESS')}</button>
        <button type="button" className="btn btn-ghost" disabled={send.isPending} onClick={() => ask('MARK_FAILED')}>{words('MARK_FAILED')}</button>
      </div>
      {asking && (
        <ConfirmDialog title={`${words(asking)}?`} action={words(asking)} pending={send.isPending} stop={stop} error={send.error} onClose={() => setAsking(null)}
          onConfirm={() => send.mutate({ path: `/staff/payments/${p.txn_id}/reconcile`, body: { decision: asking, note: note.trim() } })}>
          <p>{ANSWER[asking].effect(p)}</p>
          {asking === 'CONFIRM_SUCCESS' && p.reported_amount !== null && <p>Hệ thống ghi đủ <b>{vnd(p.amount)}</b>, không phải {vnd(p.reported_amount)} trong câu trả lời của cổng.</p>}
          {mayPayTwice(p) && <p className="flag flag-bad">{PAY_TWICE}</p>}
          <p>Kết quả này chỉ ghi được một lần.</p>
          <ReasonField id="pay-note" label="Căn cứ (bắt buộc)" value={note} onChange={setNote} limit={LIMITS.refund_reason} common={ANSWER[asking].common} />
        </ConfirmDialog>
      )}
    </li>
  )
}
