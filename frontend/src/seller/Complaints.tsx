import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { api, messageOf } from '../api/client'
import { openEvidence } from '../api/buyer'
import { useShopComplaints, useShopMeasures } from '../api/seller'
import { useAuth } from '../auth/AuthContext'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { complaintStatus, evidenceBySeller, issueType, measureAction, measureStatus } from '../lib/labels'
import type { SellerComplaintOut } from '../api/types'

function Explain({ c }: { c: SellerComplaintOut }) {
  const { sellerToken } = useAuth()
  const queries = useQueryClient()
  const toast = useToast()
  const files = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const stop = tooShort(text, LIMITS.explanation, 'Giải trình của cửa hàng')
  const send = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.set('explanation', text.trim())
      for (const f of Array.from(files.current?.files ?? [])) form.append('files', f)
      return api(`/sellers/me/complaints/${c.complaint_id}/explanation`, { method: 'POST', token: sellerToken, form })
    },
    onSuccess: () => { setText(''); queries.invalidateQueries({ queryKey: ['seller', 'complaints'] }); toast('Đã gửi giải trình.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  return (
    <form className="form" onSubmit={(e) => { e.preventDefault(); send.mutate() }}>
      <LimitedText id={`ex-${c.complaint_id}`} label="Giải trình của cửa hàng" value={text} onChange={setText} limit={LIMITS.explanation} rows={4} />
      <label htmlFor={`exf-${c.complaint_id}`}>Tệp kèm theo (tối đa 5)</label>
      <input id={`exf-${c.complaint_id}`} ref={files} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" />
      <WhyClosed id={`exw-${c.complaint_id}`} reason={stop} />
      <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby={`exw-${c.complaint_id}`}>Gửi giải trình</button>
    </form>
  )
}

export function ShopComplaints() {
  const list = useShopComplaints()
  const { sellerToken } = useAuth()
  const toast = useToast()
  if (list.isLoading) return <Loading />
  if (list.isError) return <ErrorState error={list.error} retry={() => list.refetch()} />
  const items = [...(list.data ?? [])].sort((a, b) => b.complaint_id - a.complaint_id)
  return (
    <div className="wrap narrow">
      <h1>Khiếu nại về cửa hàng</h1>
      {items.length === 0 && <Empty title="Chưa có khiếu nại nào" />}
      <ul className="plain">
        {items.map((c) => (
          <li key={c.complaint_id} className="panel">
            <div className="order-head"><b>{c.tracking_code}</b><span className="status">{complaintStatus(c.status)}</span></div>
            <p>{issueType(c.issue_type)} · đơn của cửa hàng #{c.shop_order_id} · {when(c.submitted_at)}</p>
            <p>{c.description}</p>
            {c.evidence.map((ev) => (
              <p key={ev.evidence_id}><button type="button" className="linklike" onClick={() => openEvidence(ev.evidence_id, sellerToken).catch(() => toast('Không mở được tệp.', 'error'))}>Tệp #{ev.evidence_id}</button> <span className="muted">{evidenceBySeller(ev.submitted_by)}</span></p>
            ))}
            {c.seller_explanation && <p className="flag flag-warn">Giải trình của bạn: {c.seller_explanation}</p>}
            {c.status === 'AWAITING_SELLER' && !c.seller_explanation && <Explain c={c} />}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function ShopMeasures() {
  const list = useShopMeasures()
  if (list.isLoading) return <Loading />
  if (list.isError) return <ErrorState error={list.error} retry={() => list.refetch()} />
  const items = list.data ?? []
  return (
    <div className="wrap narrow">
      <h1>Biện pháp áp dụng</h1>
      <p className="muted">Biện pháp do nhân viên đề xuất sau khiếu nại. Bạn chỉ xem, không sửa được.</p>
      {items.length === 0 && <Empty title="Chưa có biện pháp nào" />}
      <ul className="plain">
        {items.map((m) => (
          <li key={m.measure_id} className="panel">
            <div className="order-head"><b>{measureAction(m.action)}{m.product_id ? ` · sản phẩm #${m.product_id}` : ''}{m.batch_id ? ` · lô #${m.batch_id}` : ''}</b><span className="status">{measureStatus(m.status)}</span></div>
            <p>{m.reason}</p>
            <p className="muted">Đề xuất {when(m.proposed_at)}{m.lifted_at ? ` · gỡ ${when(m.lifted_at)}` : ''}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}
