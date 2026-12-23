import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { openFile, useApplication, useApplicationQueue, useStaffApi } from '../api/staff'
import type { ApplicationDetailOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DecisionForm, type Decision } from './DecisionForm'
import { DocCheck } from './DocCheck'
import { DocumentNeeds } from './DocumentNeeds'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { day, isPast, when } from '../lib/format'
import { approveBlocked, scopesProblem, type ScopeChoice } from '../lib/reviewView'
import { applicationStatus, businessType, checkStatus, decisionType, reviewStatus, scopeStatus } from '../lib/labels'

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
                  <td>{businessType(a.business_type)}</td>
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
  const toast = useToast()
  return (
    <div className="table-wrap">
      <table className="data">
        <thead><tr><th>Loại giấy tờ</th><th>Số</th><th>Nơi cấp</th><th>Hiệu lực</th><th>Tệp</th><th>Kiểm tra</th></tr></thead>
        <tbody>
          {app.documents.map((d) => (
            <tr key={d.document_id}>
              <td>{d.type_name}{d.application_id !== app.application_id && <span className="muted"> (nộp ở vòng trước)</span>}</td>
              <td>{d.document_no ?? '—'}</td>
              <td>{d.issuer}</td>
              <td>{d.expiry_date ? `đến ${day(d.expiry_date)}` : 'Không thời hạn'}{isPast(d.expiry_date) && <b className="err"> · đã hết hạn</b>}</td>
              <td>
                <button type="button" className="linklike" onClick={() => openFile(`/documents/${d.document_id}/file`, staffToken).catch(() => toast('Không mở được tệp.', 'error'))}>
                  Mở tệp
                </button>
              </td>
              <td>
                {d.check_status === 'UNCHECKED' ? (
                  <DocCheck documentId={d.document_id} typeName={d.type_name} />
                ) : (
                  <span>{checkStatus(d.check_status)}{d.verify_source ? ` · ${d.verify_source}` : ''}{d.check_reason ? ` · ${d.check_reason}` : ''}</span>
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
  const [decision, setDecision] = useState<Decision | null>(null)
  const [chosen, setChosen] = useState<Record<number, ScopeChoice | undefined>>({})
  const decide = useMutation({
    mutationFn: (reason: string) => {
      const scopes = decision === 'APPROVE' ? (detail.data?.scopes ?? []).map((s) => ({ category_id: s.category_id, status: chosen[s.category_id] })) : undefined
      return call(`/staff/seller-applications/${id}/decision`, { method: 'POST', json: { decision, reason, scopes } })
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
  const ids = a.scopes.map((s) => s.category_id)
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
            <dt>Loại hình</dt><dd>{businessType(a.business_type)}</dd>
            <dt>Địa chỉ</dt><dd>{a.business_address}</dd>
            <dt>Người đại diện</dt><dd>{a.representative_name} ({a.representative_id_no})</dd>
            <dt>Căn cứ miễn ATTP</dt><dd>{a.attp_exempt_basis ?? '—'}</dd>
            <dt>Email · SĐT</dt><dd>{a.seller.email} · {a.seller.phone}</dd>
          </dl>
        </section>
        <section className="panel">
          <h2>Nhóm hàng xin bán</h2>
          {pending && (
            <p className="muted">
              Chọn cho từng nhóm khi duyệt hồ sơ.{' '}
              {ids.length > 1 && <button type="button" className="linklike" onClick={() => setChosen(Object.fromEntries(ids.map((i) => [i, 'GRANTED'])))}>Cấp tất cả</button>}
            </p>
          )}
          <ul className="plain">
            {a.scopes.map((s) => (
              <li key={s.category_id} className="scope-row">
                <span>{s.category_name} {!pending && <span className="muted">({scopeStatus(s.scope_status)})</span>}</span>
                {pending && (
                  <span className="scope-choice" role="radiogroup" aria-label={`Nhóm hàng ${s.category_name}`}>
                    {([['GRANTED', 'Cấp'], ['REFUSED', 'Từ chối']] as const).map(([v, label]) => (
                      <label key={v} className={chosen[s.category_id] === v ? `on ${v === 'REFUSED' ? 'no' : ''}` : ''}>
                        <input type="radio" name={`scope-${s.category_id}`} checked={chosen[s.category_id] === v} onChange={() => setChosen({ ...chosen, [s.category_id]: v })} /> {label}
                      </label>
                    ))}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section className="panel">
        <h2>Giấy tờ trong hồ sơ</h2>
        {pending && <DocumentNeeds needs={a.document_needs} />}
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
        <DecisionForm requestLabel="Yêu cầu bổ sung" blocked={approveBlocked(a.document_needs)} problem={decision === 'APPROVE' ? scopesProblem(ids, chosen) : null}
          pending={decide.isPending} decision={decision} onDecision={setDecision} onSubmit={(reason) => decide.mutate(reason)} />
      ) : (
        <p className="muted">Hồ sơ này không còn ở trạng thái chờ duyệt.</p>
      )}
    </div>
  )
}
