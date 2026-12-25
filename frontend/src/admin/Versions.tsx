import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, messageOf } from '../api/client'
import { errorMessages } from '../api/errorMessages'
import { fetchImage, openFile, useStaffApi, useVersion, useVersionQueue } from '../api/staff'
import { useAuth } from '../auth/AuthContext'
import { DecisionForm, type Decision } from './DecisionForm'
import { DocCheck } from './DocCheck'
import { DocumentNeeds } from './DocumentNeeds'
import { approveBlocked, labelReading, paperId } from '../lib/reviewView'
import { Fact, FieldIssues, IssueSummary, NoteEditor } from '../components/FieldIssues'
import { Pager } from '../components/Pager'
import { Empty, QueryState } from '../components/States'
import { useToast } from '../components/Toast'
import { fieldAnchor, notesToSend } from '../lib/fieldIssues'
import { VERSION_REASONS } from '../lib/commonReasons'
import { focusResult } from '../lib/focusResult'
import { vnd, when } from '../lib/format'
import { IssueContext } from '../lib/issueContext'
import { avoidState, checkStatus, decisionType, imageFace, reviewStatus } from '../lib/labels'
import { PAGE_SIZE, pageOf, useAddress, useBackTo, useHere } from '../lib/useAddress'

const STATUSES = ['PENDING', 'NEED_MORE', 'APPROVED', 'REJECTED']
const LABELS = { APPROVE: 'Duyệt sản phẩm', REQUEST_MORE: 'Yêu cầu bổ sung', REJECT: 'Từ chối sản phẩm' }
const DONE = { APPROVE: 'Đã duyệt sản phẩm.', REQUEST_MORE: 'Đã gửi yêu cầu bổ sung cho người bán.', REJECT: 'Đã từ chối sản phẩm.' }
const EFFECTS = {
  APPROVE: 'Bản này được dùng để bán. Người mua thấy sản phẩm khi còn lô hàng bán được.',
  REQUEST_MORE: 'Người bán đọc được ghi chú này ở kênh người bán và có thể sửa rồi nộp lại.',
  REJECT: 'Bản này không được bán. Người bán đọc được lý do.',
}

export function Versions() {
  const { one, set, page, setPage } = useAddress()
  const status = one('trang-thai', STATUSES)
  const here = useHere()
  const list = useVersionQueue(status)
  const { at, rows } = pageOf(list.data ?? [], page)
  return (
    <div className="wrap">
      <h1>Phiên bản sản phẩm</h1>
      <div className="filters-row">
        <label className="inline-field">
          Trạng thái{' '}
          <select value={status} onChange={(e) => set({ 'trang-thai': e.target.value === STATUSES[0] ? null : e.target.value })}>
            {STATUSES.map((s) => (
              <option key={s} value={s}>{reviewStatus(s)}</option>
            ))}
          </select>
        </label>
      </div>
      <QueryState q={list} />
      {list.data && list.data.length === 0 && <Empty title="Không có phiên bản nào ở trạng thái này" />}
      {rows.length > 0 && (
        <div className="table-wrap">
          <table className="data cards">
            <thead>
              <tr><th>Sản phẩm</th><th>Nhóm hàng</th><th>Cảnh báo</th><th>Nộp lúc</th></tr>
            </thead>
            <tbody>
              {rows.map((v) => (
                <tr key={v.version_id}>
                  <td data-label="Sản phẩm"><span><Link to={`/admin/phien-ban-san-pham/${v.version_id}`} state={here}>{v.product_name}</Link><span className="muted block">Bản {v.version_no} · {v.seller.shop_name}</span></span></td>
                  <td data-label="Nhóm hàng"><span>{v.category.category_name}<span className="muted block">{v.diet_type === 'VEGAN' ? 'Thuần chay' : v.diet_type === 'VEGETARIAN' ? 'Chay' : v.diet_type}</span></span></td>
                  <td data-label="Cảnh báo"><div>
                    {v.conflict_flag && <span className="status status-rejected">Nhãn mâu thuẫn</span>}{' '}
                    {v.non_vegetarian_words.length > 0 && <span className="status status-rejected">Có từ không chay: {v.non_vegetarian_words.join(', ')}</span>}{' '}
                    {v.missing_document_count > 0 && <span className="muted">thiếu {v.missing_document_count} giấy tờ</span>}
                    {!v.conflict_flag && !v.non_vegetarian_words.length && !v.missing_document_count && 'Không có'}
                  </div></td>
                  <td data-label="Nộp lúc">{v.submitted_at ? when(v.submitted_at) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={at} pageSize={PAGE_SIZE} total={list.data?.length ?? 0} onPage={setPage} />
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
  const back = useBackTo('/admin/phien-ban-san-pham')
  const [decision, setDecision] = useState<Decision | null>(null)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const onDraft = (field: string, note: string | null) => setDrafts((d) => (note === null ? Object.fromEntries(Object.entries(d).filter(([k]) => k !== field)) : { ...d, [field]: note }))
  const written = notesToSend(drafts)
  const decide = useMutation({
    mutationFn: (reason: string) => call(`/staff/product-versions/${id}/decision`, { method: 'POST', json: { decision, reason, field_notes: written } }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['staff'] })
      toast(DONE[decision!])
      navigate(back)
      focusResult('.admin-main h1')
    },
    onError: (e) => {
      // The seller withdrew it, or somebody else decided: show how the version stands now.
      if (e instanceof ApiError && e.status === 409) { queries.invalidateQueries({ queryKey: ['staff'] }); toast(e.message, 'error') }
    },
  })
  if (!detail.data) return <QueryState q={detail} />
  const v = detail.data
  const pending = v.review_status === 'PENDING'
  // The papers are listed with their own state; the other blocks (shop, category, vegan rule) keep their sentence.
  const others = v.approval_blocks.filter((b) => b !== 'MISSING_MANDATORY_DOCUMENTS').map((b) => errorMessages[b] ?? b)
  const blocked = [approveBlocked(v.document_needs), ...others].filter(Boolean).join(' ') || null
  const batchIssues = v.field_issues.filter((i) => i.field.startsWith('batch:'))
  const faces = ['FRONT', 'INGREDIENTS', 'BARCODE', 'OTHER'].filter((f) => v.images.some((i) => i.face === f) || v.field_issues.some((i) => i.field === `image:${f}`))
  const papers = [...new Map([
    ...v.documents.map((d) => [d.doc_type_id, d.type_name] as const),
    ...v.document_needs.map((n) => [n.doc_type_id, n.type_name] as const),
    ...(v.last_review?.notes ?? []).filter((n) => n.field.startsWith('doc:')).map((n) => [Number(n.field.slice(4)), n.label] as const),
  ])]
  const notesProblem = decision === 'APPROVE' && written.length > 0 ? `Bạn đã viết ${written.length} ghi chú ở từng ô. Ghi chú chỉ gửi được khi chọn Yêu cầu bổ sung hoặc Từ chối; bỏ ghi chú nếu muốn duyệt.` : null
  return (
    <IssueContext.Provider value={{ issues: v.field_issues, notes: v.last_review?.notes ?? [], review: true, ...(pending ? { drafts, onDraft } : {}) }}>
    <div className="wrap">
      <QueryState q={detail} />
      <p><Link to={back}>← Danh sách phiên bản</Link></p>
      <h1>{v.product_name} <span className="muted">· bản {v.version_no}</span></h1>
      <p className="muted">{v.seller.shop_name} · {v.category.category_name} · {reviewStatus(v.review_status)}{v.submitted_at ? ` · nộp ${when(v.submitted_at)}` : ''}</p>
      {v.withdrawn_at && (
        <p className="flag flag-warn" role="alert">
          Người bán đã rút lại bản này lúc {when(v.withdrawn_at)} để sửa, nên không cần duyệt nữa. Bản sửa sẽ vào hàng chờ khi được nộp lại. <Link to={back}>Về danh sách chờ duyệt</Link>
        </p>
      )}
      {v.conflict_flag && (
        <p className="flag flag-warn" role="alert">
          Nhãn có dấu hiệu mâu thuẫn với khai báo
          {v.label_check.vegetarian_claims.length > 0 && <> (nhãn ghi: {v.label_check.vegetarian_claims.join(', ')})</>}
          {v.label_check.avoid_conflicts.length > 0 && <>; nguyên liệu nghi ngờ: {v.label_check.avoid_conflicts.map((c) => `${c.item_name} (khai: ${avoidState(c.declared)}; từ khóa ${c.keywords.join(', ')})`).join('; ')}</>}.
        </p>
      )}
      <IssueSummary title="Hệ thống kiểm tra" />
      {v.last_review && v.last_review.version_id !== v.version_id && (
        <p className="flag flag-warn">Bản {v.last_review.version_no}: {decisionType(v.last_review.decision_type)} ({when(v.last_review.decided_at)}) — {v.last_review.reason}</p>
      )}
      <div className="two-col">
        <section className="panel">
          <h2>Ảnh nhãn</h2>
          {faces.length === 0 ? <p className="muted">Chưa có ảnh.</p> : (
            <div className="label-grid">
              {faces.map((f) => (
                <div key={f} id={fieldAnchor(`image:${f}`)} tabIndex={-1}>
                  {v.images.filter((im) => im.face === f).map((im) => <LabelImage key={im.image_id} imageId={im.image_id} face={im.face} />)}
                  <FieldIssues field={`image:${f}`} />
                  <NoteEditor field={`image:${f}`} label={`ảnh ${imageFace(f).toLowerCase()}`} />
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="panel">
          <h2>Khai báo của người bán</h2>
          <dl className="facts">
            <Fact field="category" label="Ngành hàng">{v.category.category_name}</Fact>
            <Fact field="product_name" label="Tên sản phẩm">{v.product_name}</Fact>
            <Fact field="brand" label="Thương hiệu">{v.brand ?? '—'}</Fact>
            <Fact field="manufacturer" label="Nhà sản xuất">{v.manufacturer}</Fact>
            <Fact field="origin" label="Xuất xứ">{v.origin}</Fact>
            <Fact field="pack_size" label="Quy cách">{v.pack_size}</Fact>
            <Fact field="barcode" label="Mã vạch">{v.barcode ?? '—'}</Fact>
            <Fact field="price" label="Giá">{vnd(v.current_price)}</Fact>
            <Fact field="diet_type" label="Chế độ ăn khai báo">{v.diet_type === 'VEGAN' ? 'Thuần chay' : v.diet_type === 'VEGETARIAN' ? 'Chay' : v.diet_type}</Fact>
            <Fact field="ingredients_text" label="Thành phần">{v.ingredients_text}</Fact>
            <Fact field="warnings_text" label="Cảnh báo">{v.warnings_text ?? '—'}</Fact>
            <Fact field="storage_instructions" label="Bảo quản">{v.storage_instructions}</Fact>
          </dl>
          <div id={fieldAnchor('shop')} tabIndex={-1}><FieldIssues field="shop" /></div>
          {batchIssues.map((i) => (<div key={i.field} id={fieldAnchor(i.field)} tabIndex={-1}><b>{i.label}</b><FieldIssues field={i.field} /></div>))}
          <h3>Bảng nguyên liệu cần tránh</h3>
          <table className="data">
            <thead><tr><th>Nguyên liệu</th><th>Khai báo</th><th>Đối chiếu nhãn</th></tr></thead>
            <tbody>
              {v.avoid_statuses.map((a) => (
                <tr key={a.avoid_item_id} id={fieldAnchor(`avoid:${a.avoid_item_id}`)} tabIndex={-1}>
                  <td>{a.item_name}{a.is_animal_product ? ' (có nguồn gốc động vật)' : ''}<FieldIssues field={`avoid:${a.avoid_item_id}`} /><NoteEditor field={`avoid:${a.avoid_item_id}`} label={a.item_name} /></td>
                  <td>{avoidState(a.status)}</td>
                  <td>{a.label_conflict ? <b className="err">{labelReading(a)}</b> : labelReading(a)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {v.missing_avoid_items.length > 0 && <p className="flag flag-warn">Chưa khai: {v.missing_avoid_items.map((m) => m.item_name).join(', ')}</p>}
        </section>
      </div>
      <section className="panel">
        <h2>Giấy tờ của sản phẩm</h2>
        {papers.length === 0 ? <p className="muted">Chưa gắn giấy tờ.</p> : (
          <ul className="plain">
            {papers.map(([typeId, name]) => (
              <li key={typeId} id={fieldAnchor(`doc:${typeId}`)} tabIndex={-1}>
                <b>{name}</b>
                {v.documents.filter((d) => d.doc_type_id === typeId).map((d) => (
              <div key={d.document_id}>
                <span id={paperId(d.document_id)}>{d.issuer} · {checkStatus(d.check_status)}{d.verify_source ? ` (${d.verify_source})` : ''}</span>{' '}
                <button type="button" className="linklike" onClick={() => openFile(`/documents/${d.document_id}/file`, staffToken).catch(() => toast('Không mở được tệp.', 'error'))}>Mở tệp</button>
                {d.check_reason && <span className="err">Lý do: {d.check_reason}</span>}
                {d.check_status === 'UNCHECKED' && <DocCheck documentId={d.document_id} typeName={d.type_name} />}
              </div>
                ))}
                <FieldIssues field={`doc:${typeId}`} />
                <NoteEditor field={`doc:${typeId}`} label={name} />
              </li>
            ))}
          </ul>
        )}
        {pending && <DocumentNeeds needs={v.document_needs} />}
      </section>
      {v.decisions.length > 0 && (
        <section className="panel">
          <h2>Quyết định trước đó</h2>
          <ul className="plain">
            {v.decisions.map((d, i) => <li key={i}>{decisionType(d.decision_type)} · {when(d.decided_at)} — {d.reason}</li>)}
          </ul>
        </section>
      )}
      {pending ? (
        <DecisionForm labels={LABELS} effects={EFFECTS} common={VERSION_REASONS} blocked={blocked} problem={() => notesProblem}
          extra={<p className="muted">{written.length > 0 ? `Gửi kèm ${written.length} ghi chú ở từng ô.` : 'Có thể bấm “Ghi chú” cạnh từng ô, ảnh hoặc giấy tờ để chỉ rõ chỗ cần sửa.'}</p>} pending={decide.isPending} decision={decision} error={decide.isError ? messageOf(decide.error) : null} onAsk={decide.reset} onDecision={setDecision} onSubmit={decide.mutate} />
      ) : (
        <p className="muted">Phiên bản này không còn ở trạng thái chờ duyệt. <Link to={back}>Về danh sách chờ duyệt</Link></p>
      )}
    </div>
    </IssueContext.Provider>
  )
}
