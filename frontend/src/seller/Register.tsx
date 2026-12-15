import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useCategories } from '../api/hooks'
import { useDocumentTypes } from '../api/seller'
import { api, messageOf } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Field } from '../components/Field'
import { Loading } from '../components/States'
import { useToast } from '../components/Toast'

type Doc = { file: File | null; document_no: string; issuer: string; issue_date: string; expiry_date: string }
const emptyDoc: Doc = { file: null, document_no: '', issuer: '', issue_date: '', expiry_date: '' }

export function SellerRegister() {
  const categories = useCategories()
  const types = useDocumentTypes('SELLER')
  const navigate = useNavigate()
  const toast = useToast()
  const { loginSeller } = useAuth()
  const [f, setF] = useState({ shop_name: '', email: '', password: '', phone: '', pickup_address: '', legal_name: '', tax_code: '', business_type: 'HOUSEHOLD', business_address: '', representative_name: '', representative_id_no: '', attp_exempt_basis: '' })
  const [cats, setCats] = useState<number[]>([])
  const [docs, setDocs] = useState<Record<number, Doc>>({})
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }))
  const needed = (types.data ?? []).filter((t) => t.required_for.includes(f.business_type as 'HOUSEHOLD'))
  const chosenDocs = needed.map((t) => ({ t, d: docs[t.doc_type_id] ?? emptyDoc })).filter((x) => x.d.file)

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
      for (const x of chosenDocs) form.append('files', x.d.file as File)
      await api('/sellers/register', { method: 'POST', form })
      // The shop just typed this password; it is used once to open the seller session and is not stored.
      await loginSeller(f.email.trim(), f.password)
    },
    onSuccess: () => {
      toast('Đã gửi hồ sơ. Nhân viên sẽ xem xét hồ sơ của bạn.')
      navigate('/ban-hang', { replace: true })
    },
  })
  function submit(e: FormEvent) {
    e.preventDefault()
    send.mutate()
  }
  const toggle = (id: number) => setCats((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]))
  const setDoc = (id: number, patch: Partial<Doc>) => setDocs((d) => ({ ...d, [id]: { ...(d[id] ?? emptyDoc), ...patch } }))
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
          <Field label="Tên cửa hàng" htmlFor="rg-shop"><input id="rg-shop" value={f.shop_name} onChange={set('shop_name')} required maxLength={100} /></Field>
          <Field label="Email đăng nhập" htmlFor="rg-email"><input id="rg-email" type="email" value={f.email} onChange={set('email')} required autoComplete="off" /></Field>
          <Field label="Mật khẩu" htmlFor="rg-pass" hint="Mật khẩu riêng của cửa hàng, khác mật khẩu tài khoản mua hàng."><input id="rg-pass" type="password" value={f.password} onChange={set('password')} required minLength={8} autoComplete="new-password" /></Field>
          <Field label="Điện thoại" htmlFor="rg-phone"><input id="rg-phone" value={f.phone} onChange={set('phone')} required inputMode="tel" /></Field>
          <Field label="Địa chỉ lấy hàng" htmlFor="rg-pick" hint="Tỉnh/thành ở đây quyết định phí giao hàng của người mua."><input id="rg-pick" value={f.pickup_address} onChange={set('pickup_address')} required maxLength={255} /></Field>
        </fieldset>
        <fieldset className="panel form">
          <legend>Hồ sơ kinh doanh</legend>
          <Field label="Loại hình" htmlFor="rg-type">
            <select id="rg-type" value={f.business_type} onChange={set('business_type')}>
              <option value="HOUSEHOLD">Hộ kinh doanh</option>
              <option value="ENTERPRISE">Doanh nghiệp</option>
            </select>
          </Field>
          <Field label="Tên pháp lý" htmlFor="rg-legal"><input id="rg-legal" value={f.legal_name} onChange={set('legal_name')} required maxLength={150} /></Field>
          <Field label="Mã số thuế" htmlFor="rg-tax" hint="10 số, hoặc 10 số-3 số."><input id="rg-tax" value={f.tax_code} onChange={set('tax_code')} required pattern="\d{10}(-\d{3})?" /></Field>
          <Field label="Địa chỉ kinh doanh" htmlFor="rg-baddr"><input id="rg-baddr" value={f.business_address} onChange={set('business_address')} required maxLength={255} /></Field>
          <Field label="Người đại diện" htmlFor="rg-rep"><input id="rg-rep" value={f.representative_name} onChange={set('representative_name')} required maxLength={100} /></Field>
          <Field label="Số CCCD/CMND người đại diện" htmlFor="rg-idno" hint="9 hoặc 12 số."><input id="rg-idno" value={f.representative_id_no} onChange={set('representative_id_no')} required pattern="\d{9}(\d{3})?" /></Field>
          <Field label="Căn cứ miễn giấy ATTP (nếu có)" htmlFor="rg-attp"><input id="rg-attp" value={f.attp_exempt_basis} onChange={set('attp_exempt_basis')} maxLength={255} /></Field>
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
        </fieldset>
        <fieldset className="panel form">
          <legend>Giấy tờ</legend>
          <p className="muted">Có thể nộp sau, từ trang tổng quan. Hồ sơ thiếu giấy bắt buộc sẽ được yêu cầu bổ sung.</p>
          {needed.map((t) => {
            const d = docs[t.doc_type_id] ?? emptyDoc
            const id = `rg-doc-${t.doc_type_id}`
            return (
              <div key={t.doc_type_id} className="doc-block">
                <b>{t.type_name}</b>
                <Field label="Tệp (PDF, JPG, PNG)" htmlFor={id}><input id={id} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => setDoc(t.doc_type_id, { file: e.target.files?.[0] ?? null })} /></Field>
                {d.file && (
                  <>
                    <Field label="Số giấy" htmlFor={id + '-no'}><input id={id + '-no'} value={d.document_no} onChange={(e) => setDoc(t.doc_type_id, { document_no: e.target.value })} /></Field>
                    <Field label="Nơi cấp" htmlFor={id + '-is'}><input id={id + '-is'} value={d.issuer} onChange={(e) => setDoc(t.doc_type_id, { issuer: e.target.value })} required /></Field>
                    <Field label="Ngày cấp" htmlFor={id + '-d'}><input id={id + '-d'} type="date" value={d.issue_date} onChange={(e) => setDoc(t.doc_type_id, { issue_date: e.target.value })} required /></Field>
                    {t.has_expiry && <Field label="Ngày hết hạn" htmlFor={id + '-e'}><input id={id + '-e'} type="date" value={d.expiry_date} onChange={(e) => setDoc(t.doc_type_id, { expiry_date: e.target.value })} /></Field>}
                  </>
                )}
              </div>
            )
          })}
        </fieldset>
        {send.isError && (
          <p className="err" role="alert">
            {messageOf(send.error)}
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
