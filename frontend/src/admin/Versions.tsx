import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { errorMessages } from '../api/errorMessages'
import { fetchImage, openFile, useStaffApi, useVersion, useVersionQueue } from '../api/staff'
import { useAuth } from '../auth/AuthContext'
import { DocCheck } from './DocCheck'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'
import { avoidState, checkStatus, decisionType, imageFace, reviewStatus } from '../lib/labels'

const STATUSES = ['PENDING', 'NEED_MORE', 'APPROVED', 'REJECTED']

export function Versions() {
  const [status, setStatus] = useState('PENDING')
  const list = useVersionQueue(status)
  return (
    <div className="wrap">
      <h1>Phiên bản sản phẩm chờ duyệt</h1>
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
      {list.data && list.data.length === 0 && <Empty title="Không có phiên bản nào ở trạng thái này" />}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Mã</th><th>Sản phẩm</th><th>Cửa hàng</th><th>Nhóm hàng</th><th>Khai báo</th><th>Cảnh báo</th><th>Nộp lúc</th><th /></tr>
            </thead>
            <tbody>
              {list.data.map((v) => (
                <tr key={v.version_id}>
                  <td>#{v.version_id}</td>
                  <td>{v.product_name} <span className="muted">(bản {v.version_no})</span></td>
                  <td>{v.seller.shop_name}</td>
                  <td>{v.category.category_name}</td>
                  <td>{v.diet_type === 'VEGAN' ? 'Thuần chay' : v.diet_type === 'VEGETARIAN' ? 'Chay' : v.diet_type}</td>
                  <td>
                    {v.conflict_flag && <span className="status status-rejected">Nhãn mâu thuẫn</span>}{' '}
                    {v.missing_document_count > 0 && <span className="muted">thiếu {v.missing_document_count} giấy tờ</span>}
                  </td>
                  <td>{v.submitted_at ? when(v.submitted_at) : '—'}</td>
                  <td><Link to={`/admin/phien-ban-san-pham/${v.version_id}`}>Xem</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function LabelImage({ imageId, face }: { imageId: number; face: string }) {
  const { staffToken } = useAuth()
  const img = useQuery({ queryKey: ['staff', 'image', imageId, staffToken], queryFn: () => fetchImage(`/product-images/${imageId}/file`, staffToken), staleTime: Infinity })
  return (
    <figure className="label-fig">
      {img.data ? <img src={img.data} alt={`Ảnh nhãn: ${imageFace(face)}`} /> : <div className="label-fig-empty">{img.isError ? 'Không tải được ảnh' : 'Đang tải ảnh…'}</div>}
      <figcaption>{imageFace(face)}</figcaption>
    </figure>
  )
}

export function VersionDetail() {
  const id = Number(useParams().id)
  const detail = useVersion(id)
  const { staffToken } = useAuth()
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const [decision, setDecision] = useState<'APPROVE' | 'REQUEST_MORE' | 'REJECT'>('APPROVE')
  const [reason, setReason] = useState('')
  const decide = useMutation({
    mutationFn: () => call(`/staff/product-versions/${id}/decision`, { method: 'POST', json: { decision, reason: reason.trim() } }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['staff'] })
      toast('Đã ghi quyết định.')
      navigate('/admin/phien-ban-san-pham')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (detail.isLoading) return <Loading />
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />
  const v = detail.data!
  const pending = v.review_status === 'PENDING'
  return (
    <div className="wrap">
      <p><Link to="/admin/phien-ban-san-pham">← Danh sách phiên bản</Link></p>
      <h1>{v.product_name} <span className="muted">· bản {v.version_no}</span></h1>
      <p className="muted">{v.seller.shop_name} · {v.category.category_name} · {reviewStatus(v.review_status)}{v.submitted_at ? ` · nộp ${when(v.submitted_at)}` : ''}</p>
      {v.conflict_flag && (
        <p className="flag flag-warn" role="alert">
          Nhãn có dấu hiệu mâu thuẫn với khai báo
          {v.label_check.vegetarian_claims.length > 0 && <> (nhãn ghi: {v.label_check.vegetarian_claims.join(', ')})</>}
          {v.label_check.avoid_conflicts.length > 0 && <>; nguyên liệu nghi ngờ: {v.label_check.avoid_conflicts.map((c) => `${c.item_name} (khai: ${avoidState(c.declared)}; từ khóa ${c.keywords.join(', ')})`).join('; ')}</>}.
        </p>
      )}
      <div className="two-col">
        <section className="panel">
          <h2>Ảnh nhãn</h2>
          {v.images.length === 0 ? <p className="muted">Chưa có ảnh.</p> : (
            <div className="label-grid">
              {v.images.map((im) => <LabelImage key={im.image_id} imageId={im.image_id} face={im.face} />)}
            </div>
          )}
        </section>
        <section className="panel">
          <h2>Khai báo của người bán</h2>
          <dl className="facts">
            <dt>Thương hiệu</dt><dd>{v.brand ?? '—'}</dd>
            <dt>Nhà sản xuất</dt><dd>{v.manufacturer}</dd>
            <dt>Xuất xứ</dt><dd>{v.origin}</dd>
            <dt>Quy cách</dt><dd>{v.pack_size}</dd>
            <dt>Mã vạch</dt><dd>{v.barcode ?? '—'}</dd>
            <dt>Giá</dt><dd>{vnd(v.current_price)}</dd>
            <dt>Chế độ ăn khai báo</dt><dd>{v.diet_type === 'VEGAN' ? 'Thuần chay' : v.diet_type === 'VEGETARIAN' ? 'Chay' : v.diet_type}</dd>
            <dt>Thành phần</dt><dd>{v.ingredients_text}</dd>
            <dt>Cảnh báo</dt><dd>{v.warnings_text ?? '—'}</dd>
            <dt>Bảo quản</dt><dd>{v.storage_instructions}</dd>
          </dl>
          <h3>Bảng nguyên liệu cần tránh</h3>
          <table className="data">
            <thead><tr><th>Nguyên liệu</th><th>Khai báo</th><th>Đối chiếu nhãn</th></tr></thead>
            <tbody>
              {v.avoid_statuses.map((a) => (
                <tr key={a.avoid_item_id}>
                  <td>{a.item_name}{a.is_animal_product ? ' (có nguồn gốc động vật)' : ''}</td>
                  <td>{avoidState(a.status)}</td>
                  <td>{a.label_conflict ? <b className="err">Nhãn có từ khóa</b> : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {v.missing_avoid_items.length > 0 && <p className="flag flag-warn">Chưa khai: {v.missing_avoid_items.map((m) => m.item_name).join(', ')}</p>}
        </section>
      </div>
      <section className="panel">
        <h2>Giấy tờ của sản phẩm</h2>
        {v.documents.length === 0 ? <p className="muted">Chưa gắn giấy tờ.</p> : (
          <ul className="plain">
            {v.documents.map((d) => (
              <li key={d.document_id}>
                {d.type_name} · {d.issuer} · {checkStatus(d.check_status)}{d.verify_source ? ` (${d.verify_source})` : ''}{' '}
                <button type="button" className="linklike" onClick={() => openFile(`/documents/${d.document_id}/file`, staffToken).catch(() => toast('Không mở được tệp.', 'error'))}>Mở tệp</button>
                {d.check_status === 'UNCHECKED' && <DocCheck documentId={d.document_id} />}
              </li>
            ))}
          </ul>
        )}
        {v.missing_document_types.length > 0 && <p className="flag flag-warn">Còn thiếu: {v.missing_document_types.map((t) => t.type_name).join(', ')}</p>}
      </section>
      {v.approval_blocks.length > 0 && <p className="flag flag-warn">Chưa thể duyệt: {v.approval_blocks.map((b) => errorMessages[b] ?? b).join('; ')}</p>}
      {v.decisions.length > 0 && (
        <section className="panel">
          <h2>Quyết định trước đó</h2>
          <ul className="plain">
            {v.decisions.map((d, i) => <li key={i}>{decisionType(d.decision_type)} · {when(d.decided_at)} — {d.reason}</li>)}
          </ul>
        </section>
      )}
      {pending ? (
        <form className="panel form" onSubmit={(e) => { e.preventDefault(); decide.mutate() }}>
          <h2>Quyết định</h2>
          <div className="decide" role="radiogroup" aria-label="Quyết định">
            {([['APPROVE', 'Duyệt'], ['REQUEST_MORE', 'Cần bổ sung'], ['REJECT', 'Từ chối']] as const).map(([val, label]) => (
              <label key={val} className={decision === val ? 'on' : ''}>
                <input type="radio" name="decision" checked={decision === val} onChange={() => setDecision(val)} /> {label}
              </label>
            ))}
          </div>
          <label htmlFor="reason">Ghi chú gửi người bán (bắt buộc)</label>
          <textarea id="reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required />
          <button type="submit" className="btn btn-primary" disabled={decide.isPending || reason.trim().length === 0}>Gửi quyết định</button>
        </form>
      ) : (
        <p className="muted">Phiên bản này không còn ở trạng thái chờ duyệt.</p>
      )}
    </div>
  )
}
