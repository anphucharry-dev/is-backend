import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useCategories } from '../api/hooks'
import { useDocumentTypes } from '../api/seller'
import { ApiError, api, type ValidationDetail } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Field } from '../components/Field'
import { Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { useFormErrors } from '../lib/useFormErrors'

type Doc = { file: File | null; document_no: string; issuer: string; issue_date: string; expiry_date: string }
const emptyDoc: Doc = { file: null, document_no: '', issuer: '', issue_date: '', expiry_date: '' }

const SELLER_REGISTER_FIELDS = [
  'shop_name',
  'email',
  'password',
  'phone',
  'pickup_address',
  'legal_name',
  'tax_code',
  'business_type',
  'business_address',
  'representative_name',
  'representative_id_no',
  'attp_exempt_basis',
  'category_ids',
] as const

const DOC_FIELD_ALIASES: Record<string, string> = {
  doc_number: 'document_no',
  document_no: 'document_no',
  issue_place: 'issuer',
  issuer: 'issuer',
  issue_date: 'issue_date',
  expiry_date: 'expiry_date',
  file: 'file',
  files: 'file',
}

export function SellerRegister() {
  const categories = useCategories()
  const types = useDocumentTypes('SELLER')
  const navigate = useNavigate()
  const toast = useToast()
  const { loginSeller } = useAuth()
  const [f, setF] = useState({ shop_name: '', email: '', password: '', phone: '', pickup_address: '', legal_name: '', tax_code: '', business_type: 'HOUSEHOLD', business_address: '', representative_name: '', representative_id_no: '', attp_exempt_basis: '' })
  const [cats, setCats] = useState<number[]>([])
  const [docs, setDocs] = useState<Record<number, Doc>>({})
  const [docErrors, setDocErrors] = useState<Record<string, string>>({})
  const { fieldErrors, unmappedErrors, generalError, clearAll, clearField, applyError } = useFormErrors({
    knownFields: SELLER_REGISTER_FIELDS,
  })
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => {
    clearField(k)
    setF((s) => ({ ...s, [k]: e.target.value }))
  }
  const needed = (types.data ?? []).filter((t) => t.required_for.includes(f.business_type as 'HOUSEHOLD'))
  const chosenDocs = needed.map((t) => ({ t, d: docs[t.doc_type_id] ?? emptyDoc })).filter((x) => x.d.file instanceof File && x.d.file.size > 0)

  const send = useMutation({
    mutationFn: async () => {
      const data = {
        account: { shop_name: f.shop_name.trim(), email: f.email.trim(), password: f.password, phone: f.phone.trim(), pickup_address: f.pickup_address.trim() },
        application: {
          legal_name: f.legal_name.trim(), tax_code: f.tax_code.trim(), business_type: f.business_type, business_address: f.business_address.trim(),
          representative_name: f.representative_name.trim(), representative_id_no: f.representative_id_no.trim(),
          attp_exempt_basis: f.attp_exempt_basis.trim() || null, category_ids: cats,
        },
        documents: chosenDocs.map((x, i) => ({ doc_type_id: x.t.doc_type_id, document_no: x.d.document_no.trim() || null, issuer: x.d.issuer.trim(), issue_date: x.d.issue_date, expiry_date: x.d.expiry_date || null, file_index: i })),
      }
      const form = new FormData()
      form.set('data', JSON.stringify(data))
      for (const x of chosenDocs) {
        if (x.d.file instanceof File && x.d.file.size > 0) {
          form.append('files', x.d.file)
        }
      }
      await api('/sellers/register', { method: 'POST', form })
      // The shop just typed this password; it is used once to open the seller session and is not stored.
      await loginSeller(f.email.trim(), f.password)
    },
    onSuccess: () => {
      clearAll()
      setDocErrors({})
      toast('Đã gửi hồ sơ. Nhân viên sẽ xem xét hồ sơ của bạn.')
      navigate('/ban-hang', { replace: true })
    },
    onError: (err) => {
      // Extract document-specific errors (e.g. documents.0.issue_date or doc_number) before general form errors
      const nextDocErrors: Record<string, string> = {}
      const remainingDetails: ValidationDetail[] = []
      if (err instanceof ApiError && (err.code === 'VALIDATION_ERROR' || err.status === 422) && Array.isArray(err.details)) {
        for (const raw of err.details) {
          if (!raw || typeof raw !== 'object') continue
          const item = raw as ValidationDetail
          const rawField = typeof item.field === 'string' ? item.field.trim() : ''
          const message = typeof item.message === 'string' ? item.message.trim() : ''
          if (!message) continue
          const docMatch = rawField.match(/^documents(?:\.|\[)(\d+)\]?\.([a-zA-Z0-9_]+)$/)
          if (docMatch) {
            const idx = Number(docMatch[1])
            const sub = DOC_FIELD_ALIASES[docMatch[2]] ?? docMatch[2]
            const targetDoc = chosenDocs[idx] ?? needed[idx]
            if (targetDoc) {
              nextDocErrors[`${targetDoc.t.doc_type_id}_${sub}`] = message
              continue
            }
          }
          const leaf = rawField.includes('.') ? (rawField.split('.').pop() ?? rawField) : rawField
          if (leaf in DOC_FIELD_ALIASES) {
            const sub = DOC_FIELD_ALIASES[leaf]
            const targetDoc = chosenDocs[0] ?? needed[0]
            if (targetDoc) {
              nextDocErrors[`${targetDoc.t.doc_type_id}_${sub}`] = message
              continue
            }
          }
          remainingDetails.push(item)
        }
        setDocErrors(nextDocErrors)
        applyError(new ApiError(err.status, err.code, err.message, remainingDetails))
      } else {
        setDocErrors({})
        applyError(err)
      }
    },
  })
  function submit(e: FormEvent) {
    e.preventDefault()
    clearAll()
    setDocErrors({})
    send.mutate()
  }
  const toggle = (id: number) => {
    clearField('category_ids')
    setCats((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]))
  }
  const setDoc = (id: number, patch: Partial<Doc>) => {
    setDocErrors((prev) => {
      const next = { ...prev }
      let changed = false
      for (const k of Object.keys(patch)) {
        const errKey = `${id}_${k}`
        if (errKey in next) {
          delete next[errKey]
          changed = true
        }
      }
      return changed ? next : prev
    })
    setDocs((d) => ({ ...d, [id]: { ...(d[id] ?? emptyDoc), ...patch } }))
  }
  if (categories.isLoading || types.isLoading) return <Loading />
  return (
    <section className="seller wrap narrow">
      <h1>Trở thành người bán</h1>
      <p className="muted">
        Đã có cửa hàng? <Link to="/kenh-nguoi-ban">Đăng nhập kênh người bán</Link>.
      </p>
      <form className="form" onSubmit={submit}>
        <fieldset className="panel form">
          <legend>Tài khoản cửa hàng</legend>
          <Field label="Tên cửa hàng" htmlFor="rg-shop" error={fieldErrors.shop_name}>
            <input id="rg-shop" className={fieldErrors.shop_name ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.shop_name} value={f.shop_name} onChange={set('shop_name')} required maxLength={100} />
          </Field>
          <Field label="Email đăng nhập" htmlFor="rg-email" error={fieldErrors.email}>
            <input id="rg-email" type="email" className={fieldErrors.email ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.email} value={f.email} onChange={set('email')} required autoComplete="off" />
          </Field>
          <Field label="Mật khẩu" htmlFor="rg-pass" hint="Mật khẩu riêng của cửa hàng, khác mật khẩu tài khoản mua hàng." error={fieldErrors.password}>
            <input id="rg-pass" type="password" className={fieldErrors.password ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.password} value={f.password} onChange={set('password')} required minLength={8} autoComplete="new-password" />
          </Field>
          <Field label="Điện thoại" htmlFor="rg-phone" error={fieldErrors.phone}>
            <input id="rg-phone" className={fieldErrors.phone ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.phone} value={f.phone} onChange={set('phone')} required inputMode="tel" />
          </Field>
          <Field label="Địa chỉ lấy hàng" htmlFor="rg-pick" hint="Tỉnh/thành ở đây quyết định phí giao hàng của người mua." error={fieldErrors.pickup_address}>
            <input id="rg-pick" className={fieldErrors.pickup_address ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.pickup_address} value={f.pickup_address} onChange={set('pickup_address')} required maxLength={255} />
          </Field>
        </fieldset>
        <fieldset className="panel form">
          <legend>Hồ sơ kinh doanh</legend>
          <Field label="Loại hình" htmlFor="rg-type" error={fieldErrors.business_type}>
            <select id="rg-type" className={fieldErrors.business_type ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.business_type} value={f.business_type} onChange={set('business_type')}>
              <option value="HOUSEHOLD">Hộ kinh doanh</option>
              <option value="ENTERPRISE">Doanh nghiệp</option>
            </select>
          </Field>
          <Field label="Tên pháp lý" htmlFor="rg-legal" error={fieldErrors.legal_name}>
            <input id="rg-legal" className={fieldErrors.legal_name ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.legal_name} value={f.legal_name} onChange={set('legal_name')} required maxLength={150} />
          </Field>
          <Field label="Mã số thuế" htmlFor="rg-tax" hint="10 số, hoặc 10 số-3 số." error={fieldErrors.tax_code}>
            <input id="rg-tax" className={fieldErrors.tax_code ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.tax_code} value={f.tax_code} onChange={set('tax_code')} required pattern="\d{10}(-\d{3})?" />
          </Field>
          <Field label="Địa chỉ kinh doanh" htmlFor="rg-baddr" error={fieldErrors.business_address}>
            <input id="rg-baddr" className={fieldErrors.business_address ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.business_address} value={f.business_address} onChange={set('business_address')} required maxLength={255} />
          </Field>
          <Field label="Người đại diện" htmlFor="rg-rep" error={fieldErrors.representative_name}>
            <input id="rg-rep" className={fieldErrors.representative_name ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.representative_name} value={f.representative_name} onChange={set('representative_name')} required maxLength={100} />
          </Field>
          <Field label="Số CCCD/CMND người đại diện" htmlFor="rg-idno" hint="9 hoặc 12 số." error={fieldErrors.representative_id_no}>
            <input id="rg-idno" className={fieldErrors.representative_id_no ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.representative_id_no} value={f.representative_id_no} onChange={set('representative_id_no')} required pattern="\d{9}(\d{3})?" />
          </Field>
          <Field label="Căn cứ miễn giấy ATTP (nếu có)" htmlFor="rg-attp" error={fieldErrors.attp_exempt_basis}>
            <input id="rg-attp" className={fieldErrors.attp_exempt_basis ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.attp_exempt_basis} value={f.attp_exempt_basis} onChange={set('attp_exempt_basis')} maxLength={255} />
          </Field>
        </fieldset>
        <fieldset className="panel">
          <legend>Ngành hàng muốn bán</legend>
          <div className="chips-row">
            {(categories.data ?? []).map((c) => (
              <label key={c.category_id} className="check">
                <input type="checkbox" checked={cats.includes(c.category_id)} onChange={() => toggle(c.category_id)} /> {c.category_name}
              </label>
            ))}
          </div>
          {fieldErrors.category_ids && (
            <small className="err text-red-600" role="alert">
              {fieldErrors.category_ids}
            </small>
          )}
        </fieldset>
        <fieldset className="panel form">
          <legend>Giấy tờ</legend>
          <p className="muted">Có thể nộp sau, từ trang tổng quan. Hồ sơ thiếu giấy bắt buộc sẽ được yêu cầu bổ sung.</p>
          {needed.map((t) => {
            const d = docs[t.doc_type_id] ?? emptyDoc
            const id = `rg-doc-${t.doc_type_id}`
            const errFile = docErrors[`${t.doc_type_id}_file`]
            const errNo = docErrors[`${t.doc_type_id}_document_no`]
            const errIssuer = docErrors[`${t.doc_type_id}_issuer`]
            const errIssueDate = docErrors[`${t.doc_type_id}_issue_date`]
            const errExpiry = docErrors[`${t.doc_type_id}_expiry_date`]
            return (
              <div key={t.doc_type_id} className="doc-block">
                <b>{t.type_name}</b>
                <Field label="Tệp (PDF, JPG, PNG)" htmlFor={id} error={errFile}>
                  <input id={id} type="file" className={errFile ? 'border-red-500' : undefined} aria-invalid={!!errFile} accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => setDoc(t.doc_type_id, { file: e.target.files?.[0] ?? null })} />
                </Field>
                {d.file && (
                  <>
                    <Field label="Số giấy" htmlFor={id + '-no'} error={errNo}>
                      <input id={id + '-no'} className={errNo ? 'border-red-500' : undefined} aria-invalid={!!errNo} value={d.document_no} onChange={(e) => setDoc(t.doc_type_id, { document_no: e.target.value })} />
                    </Field>
                    <Field label="Nơi cấp" htmlFor={id + '-is'} error={errIssuer}>
                      <input id={id + '-is'} className={errIssuer ? 'border-red-500' : undefined} aria-invalid={!!errIssuer} value={d.issuer} onChange={(e) => setDoc(t.doc_type_id, { issuer: e.target.value })} required />
                    </Field>
                    <Field label="Ngày cấp" htmlFor={id + '-d'} error={errIssueDate}>
                      <input id={id + '-d'} type="date" className={errIssueDate ? 'border-red-500' : undefined} aria-invalid={!!errIssueDate} value={d.issue_date} onChange={(e) => setDoc(t.doc_type_id, { issue_date: e.target.value })} required />
                    </Field>
                    {t.has_expiry && (
                      <Field label="Ngày hết hạn" htmlFor={id + '-e'} error={errExpiry}>
                        <input id={id + '-e'} type="date" className={errExpiry ? 'border-red-500' : undefined} aria-invalid={!!errExpiry} value={d.expiry_date} onChange={(e) => setDoc(t.doc_type_id, { expiry_date: e.target.value })} />
                      </Field>
                    )}
                  </>
                )}
              </div>
            )
          })}
        </fieldset>
        {unmappedErrors.length > 0 && (
          <div className="err" role="alert">
            {unmappedErrors.map((msg, i) => (
              <p key={i}>{msg}</p>
            ))}
          </div>
        )}
        {generalError && (
          <p className="err" role="alert">
            {generalError}
          </p>
        )}
        <button type="submit" className="btn btn-primary" disabled={send.isPending || cats.length === 0}>
          {send.isPending ? 'Đang gửi hồ sơ…' : 'Gửi hồ sơ đăng ký'}
        </button>
        {cats.length === 0 && <p className="muted">Chọn ít nhất một ngành hàng.</p>}
      </form>
    </section>
  )
}
