import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, messageOf } from '../api/client'
import { openEvidence, useBuyerApi, useComplaint, useComplaints, useOrders, useRefunds } from '../api/buyer'
import type { ComplaintOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Field } from '../components/Field'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { complaintOpen, complaintStatus, evidenceBy, issueType, refundStatus, verification } from '../lib/labels'

const ISSUES = ['WRONG_DESCRIPTION', 'INGREDIENT', 'DAMAGED', 'NOT_RECEIVED', 'OTHER']
const MAX_FILES = 5

export function Complaints() {
  const list = useComplaints()
  if (list.isLoading) return <Loading />
  if (list.isError) return <ErrorState error={list.error} retry={() => list.refetch()} />
  const items = [...(list.data ?? [])].sort((a, b) => b.complaint_id - a.complaint_id)
  return (
    <div className="wrap narrow">
      <div className="results-head">
        <h1>Khiếu nại</h1>
        <Link className="btn btn-primary" to="/khieu-nai/moi">
          Gửi khiếu nại
        </Link>
      </div>
      {items.length === 0 && <Empty title="Bạn chưa gửi khiếu nại nào">Khiếu nại gửi được từ đơn đã giao.</Empty>}
      <ul className="plain">
        {items.map((c) => (
          <li key={c.complaint_id} className="panel">
            <div className="order-head">
              <Link to={`/khieu-nai/${c.complaint_id}`}>
                <b>{c.tracking_code}</b>
              </Link>
              <span className="status">{complaintStatus(c.status)}</span>
            </div>
            <p>{issueType(c.issue_type)} · đơn của cửa hàng #{c.shop_order_id}</p>
            <p className="muted">Gửi {when(c.submitted_at)}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function NewComplaint() {
  const [params] = useSearchParams()
  const orders = useOrders()
  const { buyerToken } = useAuth()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const files = useRef<HTMLInputElement>(null)
  const [shopOrder, setShopOrder] = useState(params.get('don') ?? '')
  const [line, setLine] = useState('')
  const [issue, setIssue] = useState('WRONG_DESCRIPTION')
  const [description, setDescription] = useState('')
  const [fileError, setFileError] = useState('')
  const eligible = (orders.data ?? []).flatMap((o) => o.shop_orders.filter((s) => ['SHIPPING', 'DELIVERED', 'COMPLETED'].includes(s.status)))
  const chosen = eligible.find((s) => String(s.shop_order_id) === shopOrder)
  const stop = !shopOrder ? 'Chọn đơn cần khiếu nại.' : tooShort(description, LIMITS.complaint, 'Mô tả')
  const send = useMutation({
    mutationFn: () => {
      const body = new FormData()
      body.set('shop_order_id', shopOrder)
      if (line) body.set('line_id', line)
      body.set('issue_type', issue)
      body.set('description', description.trim())
      for (const f of Array.from(files.current?.files ?? [])) body.append('files', f)
      return api<ComplaintOut>('/buyers/me/complaints', { method: 'POST', token: buyerToken, form: body })
    },
    onSuccess: (c) => {
      queries.invalidateQueries({ queryKey: ['complaints'] })
      navigate(`/khieu-nai/${c.complaint_id}`, { replace: true })
    },
  })
  function submit(e: FormEvent) {
    e.preventDefault()
    if ((files.current?.files?.length ?? 0) > MAX_FILES) return setFileError(`Chỉ đính kèm tối đa ${MAX_FILES} tệp mỗi lần.`)
    setFileError('')
    send.mutate()
  }
  if (orders.isLoading) return <Loading />
  if (orders.isError) return <ErrorState error={orders.error} retry={() => orders.refetch()} />
  return (
    <div className="wrap narrow">
      <h1>Gửi khiếu nại</h1>
      {eligible.length === 0 ? (
        <Empty title="Chưa có đơn nào khiếu nại được">Khiếu nại chỉ gửi được cho đơn đã giao, hoặc đơn đang giao đã quá hạn.</Empty>
      ) : (
        <form className="panel form" onSubmit={submit}>
          <Field label="Đơn của cửa hàng" htmlFor="cp-order">
            <select
              id="cp-order"
              value={shopOrder}
              onChange={(e) => {
                setShopOrder(e.target.value)
                setLine('')
              }}
              required
            >
              <option value="">Chọn đơn</option>
              {eligible.map((s) => (
                <option key={s.shop_order_id} value={s.shop_order_id}>
                  #{s.shop_order_id} · {s.shop_name}
                </option>
              ))}
            </select>
          </Field>
          {chosen && (
            <Field label="Sản phẩm (không bắt buộc)" htmlFor="cp-line">
              <select id="cp-line" value={line} onChange={(e) => setLine(e.target.value)}>
                <option value="">Cả đơn</option>
                {chosen.lines.map((l) => (
                  <option key={l.line_id} value={l.line_id}>
                    {l.product_name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label="Vấn đề" htmlFor="cp-issue">
            <select id="cp-issue" value={issue} onChange={(e) => setIssue(e.target.value)}>
              {ISSUES.map((i) => (
                <option key={i} value={i}>
                  {issueType(i)}
                </option>
              ))}
            </select>
          </Field>
          <LimitedText id="cp-desc" label="Mô tả" value={description} onChange={setDescription} limit={LIMITS.complaint} rows={5} hint="Nêu rõ điều gì khác với nhãn hoặc mô tả sản phẩm." />
          <Field label="Ảnh hoặc tệp bằng chứng" htmlFor="cp-files" hint={`PDF, JPG, PNG, WEBP; tối đa ${MAX_FILES} tệp. Không có bằng chứng thì khiếu nại ở trạng thái chờ bổ sung (trừ "chưa nhận được hàng").`} error={fileError}>
            <input id="cp-files" ref={files} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" />
          </Field>
          {send.isError && (
            <p className="err" role="alert">
              {messageOf(send.error)}
            </p>
          )}
          <WhyClosed id="cp-stop" reason={stop} />
          <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="cp-stop">
            {send.isPending ? 'Đang gửi…' : 'Gửi khiếu nại'}
          </button>
        </form>
      )}
    </div>
  )
}

export function ComplaintDetail() {
  const id = Number(useParams().id)
  const detail = useComplaint(id)
  const call = useBuyerApi()
  const { buyerToken } = useAuth()
  const queries = useQueryClient()
  const toast = useToast()
  const files = useRef<HTMLInputElement>(null)
  const refresh = () => {
    queries.invalidateQueries({ queryKey: ['complaint', id] })
    queries.invalidateQueries({ queryKey: ['complaints'] })
  }
  const withdraw = useMutation({
    mutationFn: () => call(`/buyers/me/complaints/${id}/withdraw`, { method: 'POST' }),
    onSuccess: () => {
      refresh()
      toast('Đã rút khiếu nại.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const add = useMutation({
    mutationFn: () => {
      const body = new FormData()
      for (const f of Array.from(files.current?.files ?? [])) body.append('files', f)
      return api(`/buyers/me/complaints/${id}/evidence`, { method: 'POST', token: buyerToken, form: body })
    },
    onSuccess: () => {
      if (files.current) files.current.value = ''
      refresh()
      toast('Đã bổ sung bằng chứng.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy khiếu nại" />
  if (detail.isLoading) return <Loading />
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />
  const c = detail.data!
  return (
    <div className="wrap narrow">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/khieu-nai">Khiếu nại</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">{c.tracking_code}</span>
      </nav>
      <h1>Khiếu nại {c.tracking_code}</h1>
      <section className="panel">
        <dl className="facts wide">
          <dt>Trạng thái</dt>
          <dd>{complaintStatus(c.status)}</dd>
          <dt>Xác minh</dt>
          <dd>{verification(c.verification)}</dd>
          <dt>Vấn đề</dt>
          <dd>{issueType(c.issue_type)}</dd>
          <dt>Đơn</dt>
          <dd>
            Đơn của cửa hàng #{c.shop_order_id}
          </dd>
          <dt>Gửi lúc</dt>
          <dd>{when(c.submitted_at)}</dd>
          {c.resolved_at && (
            <>
              <dt>Kết thúc lúc</dt>
              <dd>{when(c.resolved_at)}</dd>
            </>
          )}
          {c.resolution && (
            <>
              <dt>Kết quả</dt>
              <dd>{c.resolution}</dd>
            </>
          )}
        </dl>
        <p>{c.description}</p>
      </section>
      <section className="panel">
        <h2>Bằng chứng</h2>
        {c.evidence.length === 0 ? (
          <p className="muted">Chưa có tệp nào.</p>
        ) : (
          <ul className="plain">
            {c.evidence.map((ev) => (
              <li key={ev.evidence_id}>
                <button type="button" className="linklike" onClick={() => openEvidence(ev.evidence_id, buyerToken).catch(() => toast('Không mở được tệp.', 'error'))}>
                  Tệp #{ev.evidence_id}
                </button>{' '}
                <span className="muted">
                  {evidenceBy(ev.submitted_by)} · {when(ev.uploaded_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
        {complaintOpen(c.status) && (
          <form
            className="form inline-form"
            onSubmit={(e) => {
              e.preventDefault()
              if (files.current?.files?.length) add.mutate()
            }}
          >
            <Field label="Bổ sung bằng chứng" htmlFor="ev-files" hint="Tối đa 5 tệp mỗi lần.">
              <input id="ev-files" ref={files} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" />
            </Field>
            <button type="submit" className="btn btn-ghost" disabled={add.isPending}>
              Tải lên
            </button>
          </form>
        )}
      </section>
      <section className="panel">
        <h2>Ghi chú của nhân viên</h2>
        {c.staff_notes.length === 0 ? (
          <p className="muted">Chưa có ghi chú.</p>
        ) : (
          <ul className="plain">
            {c.staff_notes.map((n, i) => (
              <li key={i}>
                <p>{n.note}</p>
                <p className="muted">{when(n.logged_at)}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
      {complaintOpen(c.status) && (
        <button type="button" className="btn btn-ghost" onClick={() => window.confirm('Rút khiếu nại này?') && withdraw.mutate()} disabled={withdraw.isPending}>
          Rút khiếu nại
        </button>
      )}
    </div>
  )
}

export function Refunds() {
  const refunds = useRefunds()
  if (refunds.isLoading) return <Loading />
  if (refunds.isError) return <ErrorState error={refunds.error} retry={() => refunds.refetch()} />
  const items = [...(refunds.data ?? [])].sort((a, b) => b.refund_id - a.refund_id)
  return (
    <div className="wrap narrow">
      <h1>Hoàn tiền</h1>
      {items.length === 0 && <Empty title="Chưa có khoản hoàn tiền nào">Khoản hoàn tiền xuất hiện khi bạn hủy đơn đã thanh toán hoặc khiếu nại được chấp nhận.</Empty>}
      <ul className="plain">
        {items.map((r) => (
          <li key={r.refund_id} className="panel">
            <div className="order-head">
              <b>{vnd(r.amount)}</b>
              <span className="status">{refundStatus(r.status)}</span>
            </div>
            <p>
              Đơn của cửa hàng #{r.shop_order_id}
              {r.complaint_id ? ` · từ khiếu nại #${r.complaint_id}` : ''}
            </p>
            <p className="muted">
              Mở {when(r.opened_at)}
              {r.decided_at ? ` · quyết định ${when(r.decided_at)}` : ''}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
