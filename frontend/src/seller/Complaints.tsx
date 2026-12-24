import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { api, messageOf } from '../api/client'
import { useShopComplaints, useShopMeasures } from '../api/seller'
import { useAuth } from '../auth/AuthContext'
import { EvidenceList, RefundLines } from '../components/CaseBits'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { sellerNext } from '../lib/complaintView'
import { when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { complaintOpen, complaintStatus, evidenceBySeller, issueType, measureAction, measureStatus, verification } from '../lib/labels'
import type { SellerComplaintOut } from '../api/types'

function Explain({ c }: { c: SellerComplaintOut }) {
  const { sellerToken } = useAuth()
  const queries = useQueryClient()
  const toast = useToast()
  const files = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const [agrees, setAgrees] = useState<boolean | null>(null)
  const stop = agrees === null ? 'Chọn đồng ý hoặc không đồng ý.' : tooShort(text, LIMITS.explanation, 'Giải thích của cửa hàng')
  const send = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.set('explanation', text.trim())
      form.set('agrees', String(agrees))
      for (const f of Array.from(files.current?.files ?? [])) form.append('files', f)
      return api(`/sellers/me/complaints/${c.complaint_id}/explanation`, { method: 'POST', token: sellerToken, form })
    },
    onSuccess: () => { queries.invalidateQueries({ queryKey: ['seller', 'complaints'] }); toast('Đã gửi câu trả lời.') },
    onError: (e) => { toast(messageOf(e), 'error'); queries.invalidateQueries({ queryKey: ['seller', 'complaints'] }) },
  })
  return (
    <form className="form" onSubmit={(e) => { e.preventDefault(); send.mutate() }}>
      <div className="decide" role="radiogroup" aria-label="Cửa hàng có đồng ý với khiếu nại không">
        {([[true, 'Đồng ý với khiếu nại'], [false, 'Không đồng ý']] as const).map(([v, label]) => (
          <label key={label} className={agrees === v ? 'on' : ''}><input type="radio" name={`ag-${c.complaint_id}`} checked={agrees === v} onChange={() => setAgrees(v)} /> {label}</label>
        ))}
      </div>
      <p className="muted">Chỉ trả lời được một lần. Đồng ý không tự hoàn tiền: kiểm duyệt viên vẫn là người quyết định. Người mua không đọc được phần giải thích này.</p>
      <LimitedText id={`ex-${c.complaint_id}`} label="Giải thích của cửa hàng" value={text} onChange={setText} limit={LIMITS.explanation} rows={4} />
      <label htmlFor={`exf-${c.complaint_id}`}>Tệp kèm theo (tối đa 5)</label>
      <input id={`exf-${c.complaint_id}`} ref={files} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" />
      <WhyClosed id={`exw-${c.complaint_id}`} reason={stop} />
      <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby={`exw-${c.complaint_id}`}>Gửi câu trả lời</button>
    </form>
  )
}

export function ShopComplaints() {
  const list = useShopComplaints()
  const { sellerToken } = useAuth()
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
            <p className="next-step"><b>{complaintOpen(c.status) ? 'Bước tiếp theo:' : 'Kết quả:'}</b> {sellerNext(c)}</p>
            <p className="user-text">{c.description}</p>
            {c.evidence.length > 0 && <EvidenceList files={c.evidence} token={sellerToken} by={evidenceBySeller} />}
            {c.staff_notes.map((n, i) => <p key={i} className="flag flag-warn user-text">Kiểm duyệt viên hỏi ({when(n.logged_at)}): {n.note}</p>)}
            {c.seller_explanation && <p className="answer user-text"><b>{c.seller_agrees === null ? 'Bạn đã trả lời' : c.seller_agrees ? 'Bạn đã đồng ý với khiếu nại' : 'Bạn không đồng ý với khiếu nại'}:</b> {c.seller_explanation}</p>}
            {c.can_answer && <Explain c={c} />}
            {c.resolution && <p className="answer user-text"><b>{c.status === 'RESOLVED' ? verification(c.verification) : 'Đã đóng'}:</b> {c.resolution}</p>}
            <RefundLines refunds={c.refunds} />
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
