import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { openFile, useApplication, useApplicationQueue, useStaffApi } from '../api/staff'
import type { ApplicationDetailOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { day, when } from '../lib/format'
import { applicationStatus, checkStatus, decisionType, reviewStatus, scopeStatus } from '../lib/labels'

const STATUSES = ['PENDING', 'NEED_MORE', 'APPROVED', 'REJECTED']

export function Applications() {
  const [status, setStatus] = useState('PENDING')
  const list = useApplicationQueue(status)
  return (
    <div className="wrap">
      <h1>Hồ sơ đăng ký người bán</h1>
      <label className="inline-field">
        Trạng thái{' '}
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{reviewStatus(s)}</option>
          ))}
        </select>
      </label>
      {list.isLoading && <Loading />}
      {list.isError && <ErrorState error={list.error} retry={() => list.refetch()} />}
      {list.data && list.data.length === 0 && <Empty title="Không có hồ sơ nào ở trạng thái này" />}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Mã hồ sơ</th><th>Cửa hàng</th><th>Vòng</th><th>Loại hình</th><th>Trạng thái</th><th>Nộp lúc</th><th /></tr>
            </thead>
            <tbody>
              {list.data.map((a) => (
                <tr key={a.application_id}>
                  <td>#{a.application_id}</td>
                  <td>{a.shop_name}</td>
                  <td>{a.round_no}</td>
                  <td>{a.business_type}</td>
                  <td>{applicationStatus(a.status)}</td>
                  <td>{when(a.submitted_at)}</td>
                  <td><Link to={`/admin/ho-so-nguoi-ban/${a.application_id}`}>Xem</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Documents({ app }: { app: ApplicationDetailOut }) {
  const { staffToken } = useAuth()
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [sources, setSources] = useState<Record<number, string>>({})
  const check = useMutation({
    mutationFn: ({ id, result }: { id: number; result: 'VALID' | 'INVALID' }) =>
      call(`/staff/documents/${id}/check`, { method: 'POST', json: { result, verify_source: sources[id]?.trim() || null } }),
    onSuccess: () => { queries.invalidateQueries({ queryKey: ['staff', 'application'] }); toast('Đã ghi kết quả kiểm tra giấy tờ.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  return (
    <div className="table-wrap">
      <table className="data">
        <thead><tr><th>Loại giấy tờ</th><th>Số</th><th>Nơi cấp</th><th>Hiệu lực</th><th>Tệp</th><th>Kiểm tra</th></tr></thead>
        <tbody>
          {app.documents.map((d) => (
            <tr key={d.document_id}>
              <td>{d.type_name}</td>
              <td>{d.document_no ?? '—'}</td>
              <td>{d.issuer}</td>
              <td>{d.expiry_date ? `đến ${day(d.expiry_date)}` : 'Không thời hạn'}</td>
              <td>
                <button type="button" className="linklike" onClick={() => openFile(`/documents/${d.document_id}/file`, staffToken).catch(() => toast('Không mở được tệp.', 'error'))}>
                  Mở tệp
                </button>
              </td>
              <td>
                {d.check_status === 'UNCHECKED' ? (
                  <div className="check-cell">
                    <input
                      aria-label={`Nguồn đối chiếu cho giấy tờ ${d.document_id}`}
                      placeholder="Nguồn đối chiếu (verify_source)"
                      value={sources[d.document_id] ?? ''}
                      onChange={(e) => setSources({ ...sources, [d.document_id]: e.target.value })}
                    />
                    <div className="row-actions">
                      <button type="button" className="btn btn-primary" disabled={check.isPending} onClick={() => check.mutate({ id: d.document_id, result: 'VALID' })}>Hợp lệ</button>
                      <button type="button" className="btn btn-ghost" disabled={check.isPending} onClick={() => check.mutate({ id: d.document_id, result: 'INVALID' })}>Không hợp lệ</button>
                    </div>
                  </div>
                ) : (
                  <span>{checkStatus(d.check_status)}{d.verify_source ? ` · ${d.verify_source}` : ''}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ApplicationDetail() {
  const id = Number(useParams().id)
  const detail = useApplication(id)
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const [decision, setDecision] = useState<'APPROVE' | 'REQUEST_MORE' | 'REJECT'>('APPROVE')
  const [reason, setReason] = useState('')
  const [refused, setRefused] = useState<Record<number, boolean>>({})
  const decide = useMutation({
    mutationFn: () => {
      const scopes = decision === 'APPROVE' ? (detail.data?.scopes ?? []).map((s) => ({ category_id: s.category_id, status: refused[s.category_id] ? 'REFUSED' : 'GRANTED' })) : undefined
      return call(`/staff/seller-applications/${id}/decision`, { method: 'POST', json: { decision, reason: reason.trim(), scopes } })
    },
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['staff'] })
      toast('Đã ghi quyết định.')
      navigate('/admin/ho-so-nguoi-ban')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (detail.isLoading) return <Loading />
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />
  const a = detail.data!
  const pending = a.status === 'PENDING'
  return (
    <div className="wrap">
      <p><Link to="/admin/ho-so-nguoi-ban">← Danh sách hồ sơ</Link></p>
      <h1>Hồ sơ #{a.application_id} · {a.seller.shop_name}</h1>
      <p className="muted">Vòng {a.round_no} · {applicationStatus(a.status)} · nộp {when(a.submitted_at)}</p>
      <div className="two-col">
        <section className="panel">
          <h2>Thông tin đăng ký</h2>
          <dl className="facts">
            <dt>Tên pháp lý</dt><dd>{a.legal_name}</dd>
            <dt>Mã số thuế</dt><dd>{a.tax_code}</dd>
            <dt>Loại hình</dt><dd>{a.business_type}</dd>
            <dt>Địa chỉ</dt><dd>{a.business_address}</dd>
            <dt>Người đại diện</dt><dd>{a.representative_name} ({a.representative_id_no})</dd>
            <dt>Căn cứ miễn ATTP</dt><dd>{a.attp_exempt_basis ?? '—'}</dd>
            <dt>Email · SĐT</dt><dd>{a.seller.email} · {a.seller.phone}</dd>
          </dl>
        </section>
        <section className="panel">
          <h2>Nhóm hàng xin bán</h2>
          <ul className="plain">
            {a.scopes.map((s) => (
              <li key={s.category_id}>
                {s.category_name} <span className="muted">({scopeStatus(s.scope_status)})</span>
                {pending && decision === 'APPROVE' && (
                  <label className="inline-field">
                    <input type="checkbox" checked={!!refused[s.category_id]} onChange={(e) => setRefused({ ...refused, [s.category_id]: e.target.checked })} /> Từ chối nhóm này
                  </label>
                )}
              </li>
            ))}
          </ul>
          {a.missing_document_types.length > 0 && (
            <p className="flag flag-warn">Còn thiếu: {a.missing_document_types.map((t) => t.type_name).join(', ')}</p>
          )}
        </section>
      </div>
      <section className="panel">
        <h2>Giấy tờ trong hồ sơ</h2>
        {a.documents.length === 0 ? <p className="muted">Hồ sơ không kèm giấy tờ.</p> : <Documents app={a} />}
      </section>
      {a.decisions.length > 0 && (
        <section className="panel">
          <h2>Quyết định trước đó</h2>
          <ul className="plain">
            {a.decisions.map((d, i) => (
              <li key={i}>{decisionType(d.decision_type)} · {when(d.decided_at)} — {d.reason}</li>
            ))}
          </ul>
        </section>
      )}
      {pending ? (
        <form className="panel form" onSubmit={(e) => { e.preventDefault(); decide.mutate() }}>
          <h2>Quyết định</h2>
          <div className="decide" role="radiogroup" aria-label="Quyết định">
            {([['APPROVE', 'Duyệt'], ['REQUEST_MORE', 'Yêu cầu bổ sung'], ['REJECT', 'Từ chối']] as const).map(([v, label]) => (
              <label key={v} className={decision === v ? 'on' : ''}>
                <input type="radio" name="decision" checked={decision === v} onChange={() => setDecision(v)} /> {label}
              </label>
            ))}
          </div>
          <label htmlFor="reason">Ghi chú gửi người bán (bắt buộc)</label>
          <textarea id="reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required />
          <button type="submit" className="btn btn-primary" disabled={decide.isPending || reason.trim().length === 0}>Gửi quyết định</button>
        </form>
      ) : (
        <p className="muted">Hồ sơ này không còn ở trạng thái chờ duyệt.</p>
      )}
    </div>
  )
}
