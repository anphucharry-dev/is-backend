import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Fragment, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useAttachPhotos, useDocumentTypes, useSellerApi, useSellerQuery, useShopProduct, useShopVersion } from '../api/seller'
import type { BatchOut, SellerDocumentOut, SellerProductDetail, VersionOut } from '../api/types'
import { Field } from '../components/Field'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { day, vnd, when } from '../lib/format'
import { checkStatus, decisionType, imageFace, purchaseBlock, reviewStatus } from '../lib/labels'
import type { ScanPhotos } from './LabelScan'
import { reusablePapers, versionStep } from '../lib/versionView'
import { cleanVersion } from './Products'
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

function Images({ version, onChange }: { version: VersionOut; onChange: () => void }) {
  const call = useSellerApi()
  const toast = useToast()
  const file = useRef<HTMLInputElement>(null)
  const [face, setFace] = useState('FRONT')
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
      {version.images.length === 0 ? <p className="muted">Chưa có ảnh nhãn.</p> : (
        <ul className="plain">
          {version.images.map((i) => (
            <li key={i.image_id} className="order-line">
              <span>{imageFace(i.face)} · tải lúc {when(i.uploaded_at)}</span>
              <span className="muted">{i.ocr_text ? `Đọc được ${i.ocr_text.length} ký tự` : 'Chưa đọc được chữ'}</span>
              <span />
              {editable && <button type="button" className="btn btn-ghost" onClick={() => remove.mutate(i.image_id)} disabled={remove.isPending}>Xóa</button>}
            </li>
          ))}
        </ul>
      )}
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
  return (
    <section className="panel">
      <h2>Giấy tờ sản phẩm</h2>
      {version.missing_document_types.length > 0 && (
        <div className="flag flag-warn">
          Còn thiếu giấy tờ bắt buộc của nhóm hàng này:
          <ul className="plain">
            {version.missing_document_types.map((m) => (
              <li key={m.doc_type_id}>
                {m.type_name}
                {editable && <> · <button type="button" className="linklike" onClick={() => setF((x) => ({ ...x, doc_type_id: String(m.doc_type_id) }))}>Tải lên giấy này</button></>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {version.documents.length === 0 ? <p className="muted">Chưa gắn giấy tờ nào.</p> : (
        <ul className="plain">{version.documents.map((d) => (<li key={d.document_id}>{d.type_name} · <span className="muted">{checkStatus(d.check_status)}{d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''}</span>{d.check_reason && <span className="err"> · Lý do: {d.check_reason}</span>}{editable && <> · <button type="button" className="linklike" disabled={attach.isPending} onClick={() => attach.mutate(attachedIds.filter((id) => id !== d.document_id))}>Gỡ khỏi phiên bản</button></>}</li>))}</ul>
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
  const save = useMutation({
    mutationFn: () => call(`/sellers/me/batches/${batch.batch_id}`, { method: 'PATCH', json: { quantity_on_hand: Number(qty) } }),
    onSuccess: () => { onChange(); toast('Đã cập nhật số lượng.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  return (
    <li className="order-line">
      <span><b>{batch.batch_code}</b> · hạn {day(batch.expiry_date)}</span>
      <span className="muted">giữ chỗ {batch.reserved_quantity} · bán được {batch.available_quantity}</span>
      <span className={`status ${batch.is_sellable ? '' : 'status-cancelled'}`}>{batch.is_locked ? 'Đã khóa' : batch.is_expired ? 'Hết hạn' : batch.is_sellable ? 'Đang bán' : 'Không bán được'}</span>
      <span className="qty-edit">
        <label className="sr-only" htmlFor={`q-${batch.batch_id}`}>Số lượng tồn của lô {batch.batch_code}</label>
        <input id={`q-${batch.batch_id}`} type="number" min={0} value={qty} onChange={(e) => setQty(e.target.value)} />
        <button type="button" className="btn btn-ghost" onClick={() => save.mutate()} disabled={save.isPending || Number(qty) === batch.quantity_on_hand}>Lưu</button>
      </span>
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
  const open = useMutation({
    mutationFn: () => call(`/sellers/me/products/${id}/versions`, { method: 'POST' }),
    onSuccess: () => { refresh(); toast('Đã tạo phiên bản mới từ bản gần nhất.') },
    onError: (e) => toast(messageOf(e), 'error'),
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
  return (
    <div className="wrap narrow">
      <nav className="crumbs" aria-label="Đường dẫn"><Link to="/ban-hang/san-pham">Sản phẩm</Link><span aria-hidden>/</span><span aria-current="page">{v.product_name}</span></nav>
      <h1>{v.product_name}</h1>
      <section className="panel">
        <dl className="facts wide">
          <dt>Ngành hàng</dt><dd>{p.category.category_name}</dd>
          <dt>Phiên bản mới nhất</dt><dd>{v.version_no} · {reviewStatus(v.review_status)}{v.submitted_at ? ` · nộp ${when(v.submitted_at)}` : ''}</dd>
          <dt>Đang bán</dt><dd>{p.is_purchasable ? `Có, còn ${p.available_quantity}` : p.purchase_blocks.map((b) => purchaseBlock(b)).join('; ')}</dd>
        </dl>
        <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); patchProduct.mutate({ current_price: Number(price) }) }}>
          <Field label={`Giá bán hiện tại: ${vnd(p.current_price)}`} htmlFor="pe-price"><input id="pe-price" type="number" min={1000} step={500} value={price} onChange={(e) => setPrice(e.target.value)} placeholder="Giá mới (đồng)" /></Field>
          <button type="submit" className="btn btn-ghost" disabled={!price || patchProduct.isPending}>Đổi giá</button>
        </form>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => patchProduct.mutate({ seller_hidden: !p.seller_hidden })} disabled={patchProduct.isPending}>{p.seller_hidden ? 'Hiện lại sản phẩm' : 'Tạm ẩn sản phẩm'}</button>
        </div>
      </section>
      {v.decisions.length > 0 && (
        <section className="panel">
          <h2>Kết quả duyệt</h2>
          <ul className="plain">{v.decisions.map((d, i) => (<li key={i}><b>{decisionType(d.decision_type)}</b> · <span className="muted">{when(d.decided_at)}</span><br />{d.reason}</li>))}</ul>
        </section>
      )}
      {v.label_check.avoid_conflicts.length > 0 && <p className="flag flag-bad">Chữ trên nhãn khác với phần khai báo ở {v.label_check.avoid_conflicts.length} mục. Hãy kiểm tra lại bản khai báo và ảnh nhãn.</p>}
      {v.missing_avoid_items.length > 0 && <p className="flag flag-warn">Chưa khai báo: {v.missing_avoid_items.map((m) => m.item_name).join(', ')}.</p>}
      <section className="panel">
        <h2>Bản khai báo (phiên bản {v.version_no})</h2>
        {editable ? (
          <VersionForm key={v.version_id + v.review_status} initial={toValues(v)} submitLabel="Lưu bản khai báo" pending={saveVersion.isPending} error={saveVersion.error} onSubmit={(v, photos) => saveVersion.mutate({ v, photos })} />
        ) : (
          <>
            {step.note && <p className={v.review_status === 'NEED_MORE' ? 'flag flag-warn' : 'muted'}>{step.note}</p>}
            <dl className="facts wide">
              <dt>Thành phần</dt><dd>{v.ingredients_text}</dd>
              {v.avoid_statuses.map((a) => (<Fragment key={a.avoid_item_id}><dt>{a.item_name}</dt><dd>{a.status === 'PRESENT' ? 'Có' : a.status === 'MAY_CONTAIN' ? 'Có thể chứa' : a.status === 'ABSENT' ? 'Không có' : 'Chưa rõ'}</dd></Fragment>))}
            </dl>
            {step.canOpenNew && (
              <button type="button" className="btn btn-primary" onClick={() => open.mutate()} disabled={open.isPending}>{step.button}</button>
            )}
          </>
        )}
      </section>
      <Images version={v} onChange={refresh} />
      <Documents version={v} onChange={refresh} />
      {editable && (
        <section className="panel">
          <h2>Nộp duyệt</h2>
          <p className="muted">Sau khi nộp, bạn không sửa được bản này cho tới khi có kết quả.</p>
          <button type="button" className="btn btn-primary" onClick={() => submit.mutate()} disabled={submit.isPending}>{submit.isPending ? 'Đang nộp…' : 'Nộp phiên bản để duyệt'}</button>
        </section>
      )}
      <Batches product={p} onChange={refresh} />
    </div>
  )
}
