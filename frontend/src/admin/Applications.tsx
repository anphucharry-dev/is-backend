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
import { applicationBlocked, asked, decisionProblem, decisionSentence, type Choices } from '../lib/reviewView'
import { LimitedText } from '../components/LimitedText'
import { LIMITS } from '../lib/limits'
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
  const [chosen, setChosen] = useState<Choices>({})
  const decide = useMutation({
    mutationFn: (reason: string) => {
      // Without an approval only the reasons are sent: nothing is granted then.
      const scopes = asked(detail.data!).map((s) => ({ category_id: s.category_id, ...chosen[s.category_id] }))
        .filter((s) => s.status === 'REFUSED' || (decision === 'APPROVE' && s.status === 'GRANTED'))
        .map((s) => ({ ...s, reason: s.status === 'REFUSED' ? s.reason!.trim() : null }))
      return call(`/staff/seller-applications/${id}/decision`, { method: 'POST', json: { decision, reason: reason || null, scopes } })
    },
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['staff'] })
      toast('Đã ghi quyết định.')
      navigate('/admin/ho-so-nguoi-ban')
    },
    onError: (e) => { toast(messageOf(e), 'error'); queries.invalidateQueries({ queryKey: ['staff', 'application', id] }) },
  })
  if (detail.isLoading) return <Loading />
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />
  const a = detail.data!
  const pending = a.status === 'PENDING'
  const wanted = asked(a)
  const held = a.held_categories
  const choose = (cid: number, patch: Partial<Choices[number]>) => setChosen((c) => ({ ...c, [cid]: { ...(c[cid] ?? { reason: '' }), ...patch } }))
  const named = (status: string) => wanted.filter((c) => chosen[c.category_id]?.status === status).map((c) => c.category_name)
  return (
    <div className="wrap">
      <p><Link to="/admin/ho-so-nguoi-ban">← Danh sách hồ sơ</Link></p>
      <h1>Hồ sơ #{a.application_id} · {a.seller.shop_name}</h1>
      <p className="muted">Vòng {a.round_no} · {applicationStatus(a.status)} · nộp {when(a.submitted_at)}</p>
      {pending && a.tax_code_owner && (
        <p className="flag flag-bad" role="alert"><b>Mã số thuế {a.tax_code} đã thuộc về cửa hàng {a.tax_code_owner.shop_name}</b> (đã được duyệt). Không duyệt được hồ sơ này. Người bán không được cho biết là cửa hàng nào, nên đừng ghi tên cửa hàng đó vào ghi chú.</p>
      )}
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
              {wanted.length ? 'Chọn cho từng nhóm. ' : 'Hồ sơ này không xin thêm nhóm hàng nào. '}
              {wanted.length > 1 && <button type="button" className="linklike" onClick={() => setChosen((c) => Object.fromEntries(wanted.map((w) => [w.category_id, { reason: c[w.category_id]?.reason ?? '', status: 'GRANTED' as const }])))}>Cấp tất cả</button>}
            </p>
          )}
          <ul className="plain">
            {pending && held.map((c) => (
              <li key={`h${c.category_id}`} className="scope-row"><span>{c.category_name}</span><span className="muted">Đang được bán, giữ nguyên</span></li>
            ))}
            {(pending ? a.scopes.filter((s) => wanted.some((w) => w.category_id === s.category_id)) : a.scopes).map((s) => (
              <li key={s.category_id} className="scope-row">
                <span>{s.category_name} {!pending && <span className="muted">({scopeStatus(s.scope_status)})</span>}</span>
                {!pending && s.reason && <p className="err user-text scope-reason">Lý do chưa cấp: {s.reason}</p>}
                {pending && (
                  <span className="scope-choice" role="radiogroup" aria-label={`Nhóm hàng ${s.category_name}`}>
                    {([['GRANTED', 'Cấp'], ['REFUSED', 'Chưa cấp']] as const).map(([v, label]) => (
                      <label key={v} className={chosen[s.category_id]?.status === v ? `on ${v === 'REFUSED' ? 'no' : ''}` : ''}>
                        <input type="radio" name={`scope-${s.category_id}`} checked={chosen[s.category_id]?.status === v} onChange={() => choose(s.category_id, { status: v })} /> {label}
                      </label>
                    ))}
                  </span>
                )}
                {pending && chosen[s.category_id]?.status === 'REFUSED' && (
                  <div className="scope-reason form">
                    <LimitedText id={`scope-why-${s.category_id}`} label={`Lý do chưa cấp ${s.category_name} (bắt buộc, người bán đọc được)`} rows={2}
                      value={chosen[s.category_id].reason} onChange={(reason) => choose(s.category_id, { reason })} limit={LIMITS.staff_reason} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section className="panel" id="giay-to" tabIndex={-1}>
        <h2>Giấy tờ của cửa hàng</h2>
        <p className="muted">Giấy tờ dùng chung cho cả cửa hàng, không theo từng nhóm hàng.</p>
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
        <DecisionForm requestLabel="Yêu cầu bổ sung" blocked={applicationBlocked(a)} noteOptional
          blockedLink={a.document_needs.length > 0 && <a href="#giay-to">Xem giấy tờ</a>}
          problem={(note) => (decision ? decisionProblem(decision, wanted, chosen, held.length > 0, note) : null)}
          summary={decision && decisionSentence(decision, named('GRANTED'), named('REFUSED'), held.map((c) => c.category_name))}
          pending={decide.isPending} decision={decision} onDecision={setDecision} onSubmit={(reason) => decide.mutate(reason)} />
      ) : (
        <p className="muted">Hồ sơ này không còn ở trạng thái chờ duyệt{a.status === 'SUPERSEDED' ? ': người bán đã nộp vòng mới' : ''}. <Link to="/admin/ho-so-nguoi-ban">Về danh sách hồ sơ</Link></p>
      )}
    </div>
  )
}
