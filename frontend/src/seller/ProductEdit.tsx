import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useContext, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useAttachPhotos, useDocumentTypes, useSellerApi, useSellerQuery, useShop, useShopProduct, useShopVersion } from '../api/seller'
import type { BatchOut, FieldIssue, SellerDocumentOut, SellerProductDetail, VersionOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Field } from '../components/Field'
import { Fact, FieldIssues, IssueSummary } from '../components/FieldIssues'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { day, vnd, when } from '../lib/format'
import { fieldAnchor, submitBlocked } from '../lib/fieldIssues'
import { IssueContext, type IssueState } from '../lib/issueContext'
import { avoidState, checkStatus, decisionType, imageFace, purchaseBlock, reviewStatus } from '../lib/labels'
import { useDebounced } from '../lib/useDebounced'
import type { ScanPhotos } from './LabelScan'
import { isResubmission, reusablePapers, versionStep } from '../lib/versionView'
import { cleanVersion } from './cleanVersion'
import { PriceField, useHighPrice } from './PriceField'
import { VersionForm, type VersionValues } from './VersionForm'

const FACES = ['FRONT', 'INGREDIENTS', 'BARCODE', 'OTHER']

function useRefresh(productId: number) {
  const queries = useQueryClient()
  return () => queries.invalidateQueries({ queryKey: ['seller'] }).then(() => productId)
}

function toValues(v: VersionOut): VersionValues {
  return {
    product_name: v.product_name, brand: v.brand ?? '', manufacturer: v.manufacturer, origin: v.origin, barcode: v.barcode ?? '', pack_size: v.pack_size,
    ingredients_text: v.ingredients_text, warnings_text: v.warnings_text ?? '', storage_instructions: v.storage_instructions, diet_type: v.diet_type as VersionValues['diet_type'],
    avoid_statuses: v.avoid_statuses.map((a) => ({ avoid_item_id: a.avoid_item_id, status: a.status })),
  }
}

/** The same declaration, whatever the order of the items and the spaces around the text: is there anything to save? */
const signature = (v: VersionValues) =>
  JSON.stringify([Object.entries(v).filter(([k]) => k !== 'avoid_statuses').map(([k, x]) => [k, String(x).trim()]).sort(), v.avoid_statuses.map((a) => `${a.avoid_item_id}${a.status}`).sort()])

function Images({ version, onChange }: { version: VersionOut; onChange: () => void }) {
  const call = useSellerApi()
  const toast = useToast()
  const file = useRef<HTMLInputElement>(null)
  const [face, setFace] = useState('FRONT')
  const { issues, notes } = useContext(IssueContext)
  const editable = versionStep(version.review_status).editable
  const add = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.set('face', face)
      form.set('file', file.current!.files![0])
      return call(`/sellers/me/versions/${version.version_id}/images`, { method: 'POST', form })
    },
    onSuccess: () => {
      if (file.current) file.current.value = ''
      onChange()
      toast('Đã tải ảnh nhãn lên.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const remove = useMutation({
    mutationFn: (id: number) => call(`/sellers/me/versions/${version.version_id}/images/${id}`, { method: 'DELETE' }),
    onSuccess: onChange,
    onError: (e) => toast(messageOf(e), 'error'),
  })
  return (
    <section className="panel">
      <h2>Ảnh nhãn sản phẩm</h2>
      <p className="muted">Ảnh nhãn là ảnh người mua thấy. Hệ thống đọc chữ trên nhãn để đối chiếu với phần khai báo.</p>
      <ul className="plain">
        {FACES.filter((f) => version.images.some((i) => i.face === f) || issues.some((i) => i.field === `image:${f}`) || notes.some((n) => n.field === `image:${f}`)).map((f) => (
          <li key={f} id={fieldAnchor(`image:${f}`)} tabIndex={-1}>
            {version.images.every((i) => i.face !== f) && <span>{imageFace(f)} · <span className="muted">chưa có ảnh</span></span>}
            {version.images.filter((i) => i.face === f).map((i) => (
              <div key={i.image_id} className="order-line">
                <span>{imageFace(i.face)} · tải lúc {when(i.uploaded_at)}</span>
                <span className="muted">{i.ocr_text ? `Đọc được ${i.ocr_text.length} ký tự` : 'Chưa đọc được chữ'}</span>
                <span />
                {editable && <button type="button" className="btn btn-ghost" onClick={() => remove.mutate(i.image_id)} disabled={remove.isPending}>Xóa</button>}
              </div>
            ))}
            <FieldIssues field={`image:${f}`} />
          </li>
        ))}
      </ul>
      {editable && (
        <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); if (file.current?.files?.length) add.mutate() }}>
          <Field label="Mặt nhãn" htmlFor="im-face">
            <select id="im-face" value={face} onChange={(e) => setFace(e.target.value)}>{FACES.map((f) => (<option key={f} value={f}>{imageFace(f)}</option>))}</select>
          </Field>
          <Field label="Ảnh (JPG, PNG, WEBP)" htmlFor="im-file"><input id="im-file" ref={file} type="file" accept=".jpg,.jpeg,.png,.webp" required /></Field>
          <button type="submit" className="btn btn-ghost" disabled={add.isPending}>{add.isPending ? 'Đang tải…' : 'Tải ảnh lên'}</button>
        </form>
      )}
    </section>
  )
}

function Documents({ version, onChange }: { version: VersionOut; onChange: () => void }) {
  const call = useSellerApi()
  const toast = useToast()
  const types = useDocumentTypes('PRODUCT')
  const mine = useSellerQuery<SellerDocumentOut[]>(['documents'], '/sellers/me/documents')
  const file = useRef<HTMLInputElement>(null)
  const [f, setF] = useState({ doc_type_id: '', document_no: '', issuer: '', issue_date: '', expiry_date: '' })
  const editable = versionStep(version.review_status).editable
  const upload = useMutation({
    mutationFn: async () => {
      const form = new FormData()
      form.set('data', JSON.stringify({ doc_type_id: Number(f.doc_type_id), document_no: f.document_no.trim() || null, issuer: f.issuer.trim(), issue_date: f.issue_date, expiry_date: f.expiry_date || null }))
      form.set('file', file.current!.files![0])
      const doc = await call<{ document_id: number }>('/sellers/me/product-documents', { method: 'POST', form })
      const ids = [...version.documents.map((d) => d.document_id), doc.document_id]
      await call(`/sellers/me/versions/${version.version_id}/documents`, { method: 'PUT', json: { document_ids: ids } })
    },
    onSuccess: () => {
      if (file.current) file.current.value = ''
      setF({ doc_type_id: '', document_no: '', issuer: '', issue_date: '', expiry_date: '' })
      onChange()
      toast('Đã tải giấy tờ và gắn vào phiên bản này.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const attach = useMutation({
    mutationFn: (ids: number[]) => call(`/sellers/me/versions/${version.version_id}/documents`, { method: 'PUT', json: { document_ids: ids } }),
    onSuccess: () => { onChange(); toast('Đã cập nhật giấy tờ của phiên bản này.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }))
  const attachedIds = version.documents.map((d) => d.document_id)
  const productTypeIds = new Set((types.data ?? []).map((t) => t.doc_type_id))
  // Papers the shop already uploaded for products (not the registration papers) and not yet on this version.
  const reusable = reusablePapers(mine.data ?? [], attachedIds, productTypeIds, new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' }))
  const { issues, notes } = useContext(IssueContext)
  // One row per kind of paper: those on this version, those still needed and those the moderator wrote about.
  const rows = [...new Map([
    ...version.documents.map((d) => [d.doc_type_id, d.type_name] as const),
    ...[...issues, ...notes].filter((i) => i.field.startsWith('doc:')).map((i) => [Number(i.field.slice(4)), i.label] as const),
  ])].map(([id, name]) => ({ id, name }))
  return (
    <section className="panel">
      <h2>Giấy tờ sản phẩm</h2>
      {rows.length === 0 ? <p className="muted">Chưa gắn giấy tờ nào.</p> : (
        <ul className="plain">
          {rows.map((t) => {
            const field = `doc:${t.id}`
            const papers = version.documents.filter((d) => d.doc_type_id === t.id)
            return (
              <li key={t.id} id={fieldAnchor(field)} tabIndex={-1}>
                <b>{t.name}</b>
                {papers.map((d) => (
                  <div key={d.document_id}>
                    <span className="muted">{checkStatus(d.check_status)}{d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''}</span>
                    {d.check_reason && !issues.some((i) => i.field === field && i.severity === 'NEEDED') && <span className="err"> · Lý do: {d.check_reason}</span>}
                    {editable && <> · <button type="button" className="linklike" disabled={attach.isPending} onClick={() => attach.mutate(attachedIds.filter((id) => id !== d.document_id))}>Gỡ khỏi phiên bản</button></>}
                  </div>
                ))}
                <FieldIssues field={field} />
                {editable && issues.some((i) => i.field === field && i.severity === 'NEEDED' && !i.waiting) && (
                  <button type="button" className="linklike" onClick={() => { setF((x) => ({ ...x, doc_type_id: String(t.id) })); file.current?.focus() }}>Tải lên giấy này</button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {editable && reusable.length > 0 && (
        <div className="doc-block">
          <b>Giấy tờ cửa hàng đã tải lên trước đó</b>
          <ul className="plain">
            {reusable.slice(0, 6).map((d) => (
              <li key={d.document_id}>
                {d.type_name} · <span className="muted">{checkStatus(d.check_status)}{d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''}</span> ·{' '}
                <button type="button" className="linklike" disabled={attach.isPending} onClick={() => attach.mutate([...attachedIds, d.document_id])}>Gắn vào phiên bản này</button>
              </li>
            ))}
          </ul>
          {reusable.length > 6 && <p className="muted">Và {reusable.length - 6} giấy tờ khác.</p>}
        </div>
      )}
      {editable && (
        <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); if (file.current?.files?.length) upload.mutate() }}>
          <b>Tải giấy tờ mới</b>
          <Field label="Loại giấy tờ" htmlFor="dc-type">
            <select id="dc-type" value={f.doc_type_id} onChange={set('doc_type_id')} required>
              <option value="">Chọn loại</option>
              {(types.data ?? []).map((t) => (<option key={t.doc_type_id} value={t.doc_type_id}>{t.type_name}</option>))}
            </select>
          </Field>
          <Field label="Tệp (PDF, JPG, PNG)" htmlFor="dc-file"><input id="dc-file" ref={file} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" required /></Field>
          <Field label="Số giấy" htmlFor="dc-no"><input id="dc-no" value={f.document_no} onChange={set('document_no')} /></Field>
          <Field label="Nơi cấp" htmlFor="dc-issuer"><input id="dc-issuer" value={f.issuer} onChange={set('issuer')} required /></Field>
          <Field label="Ngày cấp" htmlFor="dc-issue"><input id="dc-issue" type="date" value={f.issue_date} onChange={set('issue_date')} required /></Field>
          <Field label="Ngày hết hạn (nếu có)" htmlFor="dc-exp"><input id="dc-exp" type="date" value={f.expiry_date} onChange={set('expiry_date')} /></Field>
          <button type="submit" className="btn btn-ghost" disabled={upload.isPending}>Tải giấy tờ lên</button>
        </form>
      )}
    </section>
  )
}

function Batches({ product, onChange }: { product: SellerProductDetail; onChange: () => void }) {
  const call = useSellerApi()
  const toast = useToast()
  const [f, setF] = useState({ batch_code: '', expiry_date: '', quantity_on_hand: '' })
  const create = useMutation({
    mutationFn: () => call(`/sellers/me/products/${product.product_id}/batches`, { method: 'POST', json: { batch_code: f.batch_code.trim(), expiry_date: f.expiry_date, quantity_on_hand: Number(f.quantity_on_hand) } }),
    onSuccess: () => { setF({ batch_code: '', expiry_date: '', quantity_on_hand: '' }); onChange(); toast('Đã thêm lô hàng.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }))
  return (
    <section className="panel">
      <h2>Lô hàng</h2>
      <p className="muted">Người mua chỉ mua được hàng trong lô còn hạn và chưa bị khóa.</p>
      {product.batches.length === 0 ? <p className="muted">Chưa có lô hàng.</p> : (
        <ul className="plain">{product.batches.map((b) => (<BatchRow key={b.batch_id} batch={b} onChange={onChange} />))}</ul>
      )}
      <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
        <Field label="Mã lô" htmlFor="bt-code"><input id="bt-code" value={f.batch_code} onChange={set('batch_code')} required maxLength={50} /></Field>
        <Field label="Hạn sử dụng" htmlFor="bt-exp"><input id="bt-exp" type="date" value={f.expiry_date} onChange={set('expiry_date')} required /></Field>
        <Field label="Số lượng" htmlFor="bt-qty"><input id="bt-qty" type="number" min={0} value={f.quantity_on_hand} onChange={set('quantity_on_hand')} required /></Field>
        <button type="submit" className="btn btn-primary" disabled={create.isPending}>Thêm lô</button>
      </form>
    </section>
  )
}

function BatchRow({ batch, onChange }: { batch: BatchOut; onChange: () => void }) {
  const call = useSellerApi()
  const toast = useToast()
  const [qty, setQty] = useState(String(batch.quantity_on_hand))
  useEffect(() => setQty(String(batch.quantity_on_hand)), [batch.quantity_on_hand])  // a delivery lowers it: never save the old number
  const save = useMutation({
    mutationFn: () => call(`/sellers/me/batches/${batch.batch_id}`, { method: 'PATCH', json: { quantity_on_hand: Number(qty), expected_quantity: batch.quantity_on_hand } }),
    onSuccess: () => { onChange(); toast('Đã cập nhật số lượng.') },
    onError: (e) => { onChange(); toast(messageOf(e), 'error') },
  })
  const [fix, setFix] = useState<{ batch_code: string; expiry_date: string } | null>(null)
  const correct = useMutation({
    mutationFn: (body: { batch_code: string; expiry_date: string }) => call(`/sellers/me/batches/${batch.batch_id}`, { method: 'PATCH', json: { ...body, batch_code: body.batch_code.trim() } }),
    onSuccess: () => { setFix(null); onChange(); toast('Đã sửa mã lô và hạn dùng.') },
    onError: (e) => { onChange(); toast(messageOf(e), 'error') },
  })
  const id = batch.batch_id
  return (
    <li className="order-line" id={fieldAnchor(`batch:${batch.batch_id}`)} tabIndex={-1}>
      <span><b>{batch.batch_code}</b> · hạn {day(batch.expiry_date)}</span>
      <span className="muted">tồn {batch.quantity_on_hand} · giữ chỗ {batch.reserved_quantity} · bán được {batch.sellable_quantity}</span>
      <span className={`status ${batch.is_sellable ? '' : 'status-cancelled'}`}>{batch.is_locked ? 'Đã khóa' : batch.is_expired ? 'Hết hạn' : batch.is_sellable ? 'Đang bán' : 'Không bán được'}</span>
      <span className="qty-edit">
        <label className="sr-only" htmlFor={`q-${batch.batch_id}`}>Số lượng tồn của lô {batch.batch_code}</label>
        <input id={`q-${batch.batch_id}`} type="number" min={0} value={qty} onChange={(e) => setQty(e.target.value)} />
        <button type="button" className="btn btn-ghost" onClick={() => save.mutate()} disabled={save.isPending || Number(qty) === batch.quantity_on_hand}>Lưu</button>
      </span>
      <FieldIssues field={`batch:${batch.batch_id}`} className="line-extra" />
      {batch.correction_block ? (
        <p className="muted line-extra">
          Không sửa được mã lô và hạn dùng: {batch.correction_block === 'RESERVED' ? `lô đang giữ ${batch.reserved_quantity} sản phẩm cho đơn hàng.` : 'lô đã có trong đơn hàng.'}
        </p>
      ) : fix ? (
        <form className="form inline-form line-extra" onSubmit={(e) => { e.preventDefault(); correct.mutate(fix) }}>
          <Field label="Mã lô" htmlFor={`bc-${id}`}><input id={`bc-${id}`} autoFocus value={fix.batch_code} onChange={(e) => setFix({ ...fix, batch_code: e.target.value })} required maxLength={50} /></Field>
          <Field label="Hạn sử dụng" htmlFor={`be-${id}`}><input id={`be-${id}`} type="date" value={fix.expiry_date} onChange={(e) => setFix({ ...fix, expiry_date: e.target.value })} required /></Field>
          <button type="submit" className="btn btn-primary" disabled={correct.isPending}>Lưu lô</button>
          <button type="button" className="btn btn-ghost" onClick={() => setFix(null)}>Bỏ</button>
        </form>
      ) : (
        <p className="line-extra"><button type="button" className="linklike" onClick={() => setFix({ batch_code: batch.batch_code, expiry_date: batch.expiry_date })} aria-label={`Sửa mã lô, hạn dùng của lô ${batch.batch_code}`}>Sửa mã lô, hạn dùng</button></p>
      )}
    </li>
  )
}

export function ProductEdit() {
  const id = Number(useParams().id)
  const product = useShopProduct(id)
  const versionId = product.data?.latest_version.version_id
  const version = useShopVersion(versionId)
  const call = useSellerApi()
  const toast = useToast()
  const attach = useAttachPhotos()
  const refresh = useRefresh(id)
  const [price, setPrice] = useState('')
  const high = useHighPrice(price)
  const shop = useShop()
  const { sellerToken } = useAuth()
  const queries = useQueryClient()
  const [category, setCategory] = useState<number | null>(null) // chosen but not saved yet
  const form = useRef<HTMLElement>(null)
  const [opened, setOpened] = useState<number | null>(null)
  const versionReady = version.data?.version_id
  // The draft opens in the place of the version it was copied from; the keyboard lands there too.
  useEffect(() => {
    if (opened === null || versionReady !== opened) return
    form.current?.scrollIntoView({ block: 'start' })
    form.current?.focus({ preventScroll: true })
  }, [opened, versionReady])
  // Values being typed are checked too, so a message goes away as soon as its field is right.
  const [typed, setTyped] = useState<{ versionId: number; values: VersionValues } | null>(null)
  const savedValues = useMemo(() => (version.data ? toValues(version.data) : null), [version.data])
  const current = typed && typed.versionId === versionId ? typed.values : null
  const unsaved = version.data?.review_status === 'DRAFT' && !!current && !!savedValues && signature(current) !== signature(savedValues)
  const settled = useDebounced(current)
  const live = useQuery({
    queryKey: ['seller', 'field-checks', versionId, settled && signature(settled)],
    queryFn: () => call<FieldIssue[]>(`/sellers/me/versions/${versionId}/field-checks`, { method: 'POST', json: cleanVersion(settled!) }),
    enabled: unsaved && !!settled, placeholderData: keepPreviousData, retry: false,
  })
  const onValues = useMemo(() => (values: VersionValues) => { if (versionId !== undefined) setTyped({ versionId, values }) }, [versionId])
  const patchProduct = useMutation({
    mutationFn: (body: object) => call(`/sellers/me/products/${id}`, { method: 'PATCH', json: body }),
    onSuccess: () => { refresh(); toast('Đã lưu.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const saveVersion = useMutation({
    mutationFn: async ({ v, photos }: { v: VersionValues; photos: ScanPhotos }) => {
      await call(`/sellers/me/versions/${versionId}`, { method: 'PATCH', json: cleanVersion(v) })
      return attach(versionId!, photos, (version.data?.images ?? []).map((i) => i.face))
    },
    onSuccess: (added) => toast(added ? `Đã lưu bản khai báo và gắn ${added} ảnh nhãn.` : 'Đã lưu bản khai báo.'),
    onSettled: () => refresh(),
  })
  const changeCategory = useMutation({
    mutationFn: (category_id: number) => call(`/sellers/me/products/${id}`, { method: 'PATCH', json: { category_id } }),
    onSuccess: async () => { await refresh(); setCategory(null); toast('Đã đổi ngành hàng. Giấy tờ cần nộp đã được tính lại.') },
    onError: (e) => { refresh(); toast(messageOf(e), 'error') },
  })
  const open = useMutation({
    mutationFn: (how: 'open' | 'withdraw') => call<VersionOut>(how === 'withdraw' ? `/sellers/me/versions/${versionId}/withdraw` : `/sellers/me/products/${id}/versions`, { method: 'POST' }),
    onSuccess: async (draft, how) => {
      queries.setQueryData(['seller', 'version', draft.version_id, sellerToken], draft)
      setOpened(draft.version_id)
      await refresh()
      toast(how === 'withdraw' ? 'Đã rút lại. Sửa xong, nhớ bấm “Nộp duyệt lại”.' : 'Đã mở bản nháp chép từ bản gần nhất.')
    },
    // The moderator may have decided a moment earlier: show what is true now.
    onError: (e) => { refresh(); toast(messageOf(e), 'error') },
  })
  const submit = useMutation({
    mutationFn: () => call(`/sellers/me/versions/${versionId}/submit`, { method: 'POST' }),
    onSuccess: () => { refresh(); toast('Đã nộp phiên bản để nhân viên duyệt.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy sản phẩm" />
  if (product.isLoading || version.isLoading) return <Loading />
  if (product.isError) return <ErrorState error={product.error} retry={() => product.refetch()} />
  if (version.isError) return <ErrorState error={version.error} retry={() => version.refetch()} />
  const p = product.data!
  const v = version.data!
  const step = versionStep(v.review_status)
  const editable = step.editable
  const underReview = !['APPROVED', 'SUPERSEDED'].includes(v.review_status)
  const review = v.last_review
  const issueState: IssueState = { issues: underReview ? (unsaved && live.data ? live.data : v.field_issues) : [], notes: underReview ? (review?.notes ?? []) : [] }
  const granted = shop.data?.granted_categories ?? []
  const canMove = editable && p.category_lock === null && granted.some((c) => c.category_id !== p.category.category_id)
  const moved = category !== null && category !== p.category.category_id
  const blocked = submitBlocked(issueState.issues, unsaved) ?? (canMove && moved ? 'Bạn đã chọn ngành hàng khác nhưng chưa bấm “Đổi ngành hàng”.' : null)
  if (canMove) issueState.onUse = (field, value) => { if (field === 'category') changeCategory.mutate(Number(value)) }
  const again = isResubmission(p.versions)
  return (
    <IssueContext.Provider value={issueState}>
    <div className="wrap narrow">
      <nav className="crumbs" aria-label="Đường dẫn"><Link to="/ban-hang/san-pham">Sản phẩm</Link><span aria-hidden>/</span><span aria-current="page">{v.product_name}</span></nav>
      <h1>{v.product_name}</h1>
      <IssueSummary />
      <section className="panel">
        <div id={fieldAnchor('shop')} tabIndex={-1}><FieldIssues field="shop" /></div>
        <dl className="facts wide">
          {!canMove && <Fact field="category" label="Ngành hàng">{p.category.category_name}{editable && p.category_lock === 'APPROVED' && <span className="muted"> · không đổi được vì sản phẩm đã từng được duyệt</span>}</Fact>}
          <dt>Phiên bản mới nhất</dt><dd>{v.version_no} · {reviewStatus(v.review_status)}{again ? ' · Chưa nộp lại' : ''}{v.submitted_at ? ` · nộp ${when(v.submitted_at)}` : ''}</dd>
          <dt>Đang bán</dt><dd>{p.is_purchasable ? `Có, còn ${p.available_quantity}` : p.purchase_blocks.map((b) => purchaseBlock(b)).join('; ')}</dd>
        </dl>
        {canMove && (
          <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); if (moved) changeCategory.mutate(category) }}>
            <Field label="Ngành hàng" name="category" htmlFor="pe-cat">
              <select id="pe-cat" value={category ?? p.category.category_id} onChange={(e) => setCategory(Number(e.target.value))}>
                {granted.every((c) => c.category_id !== p.category.category_id) && <option value={p.category.category_id} disabled>{p.category.category_name} (chưa được cấp)</option>}
                {granted.map((c) => (<option key={c.category_id} value={c.category_id}>{c.category_name}</option>))}
              </select>
            </Field>
            <button type="submit" className="btn btn-ghost" disabled={!moved || changeCategory.isPending}>Đổi ngành hàng</button>
          </form>
        )}
        <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); high.check(p.category.category_id, id, () => patchProduct.mutate({ current_price: Number(price) }, { onSuccess: () => setPrice('') })) }}>
          <PriceField id="pe-price" label={`Giá bán hiện tại: ${vnd(p.current_price)}`} name="price" value={price} onChange={setPrice} placeholder="Giá mới (đồng)" />
          {high.question}
          <button type="submit" className="btn btn-ghost" disabled={!price || patchProduct.isPending}>Đổi giá</button>
        </form>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => patchProduct.mutate({ seller_hidden: !p.seller_hidden })} disabled={patchProduct.isPending}>{p.seller_hidden ? 'Hiện lại sản phẩm' : 'Tạm ẩn sản phẩm'}</button>
        </div>
      </section>
      {editable && review && (
        <section className="panel">
          <h2>Kiểm duyệt viên đã trả lại phiên bản {review.version_no}</h2>
          <p><b>{decisionType(review.decision_type)}</b> · <span className="muted">{when(review.decided_at)}</span><br />{review.reason}</p>
        </section>
      )}
      {v.decisions.length > 0 && (
        <section className="panel">
          <h2>Kết quả duyệt</h2>
          <ul className="plain">{v.decisions.map((d, i) => (<li key={i}><b>{decisionType(d.decision_type)}</b> · <span className="muted">{when(d.decided_at)}</span><br />{d.reason}</li>))}</ul>
        </section>
      )}
      <section className="panel under-header" ref={form} tabIndex={-1} aria-labelledby="declaration">
        <h2 id="declaration">Bản khai báo (phiên bản {v.version_no}){again && <> <span className="status status-cancelled">Chưa nộp lại</span></>}</h2>
        {editable ? (
          <VersionForm key={v.version_id + v.review_status} initial={toValues(v)} saved onValues={onValues} submitLabel="Lưu bản khai báo" pending={saveVersion.isPending} error={saveVersion.error} onSubmit={(v, photos) => saveVersion.mutate({ v, photos })} />
        ) : (
          <>
            {step.note && <p className={['NEED_MORE', 'REJECTED'].includes(v.review_status) ? 'flag flag-warn' : 'muted'}>{step.note}</p>}
            {step.next && (
              <button type="button" className="btn btn-primary" onClick={() => open.mutate(step.next!)} disabled={open.isPending}>{open.isPending ? 'Đang mở…' : step.button}</button>
            )}
            <dl className="facts wide">
              <Fact field="product_name" label="Tên sản phẩm">{v.product_name}</Fact>
              <Fact field="brand" label="Thương hiệu">{v.brand ?? '—'}</Fact>
              <Fact field="manufacturer" label="Nhà sản xuất">{v.manufacturer}</Fact>
              <Fact field="origin" label="Xuất xứ">{v.origin}</Fact>
              <Fact field="pack_size" label="Quy cách đóng gói">{v.pack_size}</Fact>
              <Fact field="barcode" label="Mã vạch (EAN)">{v.barcode ?? '—'}</Fact>
              <Fact field="diet_type" label="Loại chay">{v.diet_type === 'VEGAN' ? 'Thuần chay (Vegan)' : 'Chay'}</Fact>
              <Fact field="ingredients_text" label="Thành phần">{v.ingredients_text}</Fact>
              <Fact field="warnings_text" label="Cảnh báo">{v.warnings_text ?? '—'}</Fact>
              <Fact field="storage_instructions" label="Hướng dẫn bảo quản">{v.storage_instructions}</Fact>
              {v.avoid_statuses.map((a) => (<Fact key={a.avoid_item_id} field={`avoid:${a.avoid_item_id}`} label={a.item_name}>{avoidState(a.status)}</Fact>))}
            </dl>
          </>
        )}
      </section>
      <Images version={v} onChange={refresh} />
      <Documents version={v} onChange={refresh} />
      {editable && (
        <section className="panel">
          <h2>{again ? 'Nộp duyệt lại' : 'Nộp duyệt'}</h2>
          <p className="muted">{again ? 'Bản này chưa nộp lại nên chưa ai duyệt. ' : ''}Sau khi nộp, nếu cần sửa tiếp thì bấm “Rút lại để sửa”.</p>
          <button type="button" className="btn btn-primary" onClick={() => submit.mutate()} disabled={submit.isPending || !!blocked} aria-describedby={blocked ? 'submit-blocked' : undefined}>{submit.isPending ? 'Đang nộp…' : again ? 'Nộp duyệt lại' : 'Nộp phiên bản để duyệt'}</button>
          {blocked && <p className="flag flag-warn" id="submit-blocked">{blocked}</p>}
        </section>
      )}
      <Batches product={p} onChange={refresh} />
    </div>
    </IssueContext.Provider>
  )
}
