import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useCategories } from '../api/hooks'
import { useDocumentTypes } from '../api/seller'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Count, WhyClosed } from '../components/LimitedText'
import { LIMITS, tooShort } from '../lib/limits'
import { Field } from '../components/Field'
import { Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { useFormErrors } from '../lib/useFormErrors'
import { ApplicationFields, blankBusiness, BUSINESS_FIELDS, chosenDocs, emptyDoc, neededTypes, roundPayload, splitDocErrors, type Doc } from './ApplicationFields'

const SELLER_REGISTER_FIELDS = ['shop_name', 'email', 'password', 'phone', 'pickup_address', ...BUSINESS_FIELDS] as const

export function SellerRegister() {
  const categories = useCategories()
  const types = useDocumentTypes('SELLER')
  const navigate = useNavigate()
  const toast = useToast()
  const { loginSeller } = useAuth()
  const [f, setF] = useState({ shop_name: '', email: '', password: '', phone: '', pickup_address: '', ...blankBusiness })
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
  const needed = neededTypes(types.data, f.business_type)
  const chosen = chosenDocs(needed, docs)

  const send = useMutation({
    mutationFn: async () => {
      const data = {
        account: { shop_name: f.shop_name.trim(), email: f.email.trim(), password: f.password, phone: f.phone.trim(), pickup_address: f.pickup_address.trim() },
        ...roundPayload(f, cats, chosen),
      }
      const form = new FormData()
      form.set('data', JSON.stringify(data))
      for (const x of chosen) form.append('files', x.d.file!)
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
      const { docErrors: found, rest } = splitDocErrors(err, chosen, needed)
      setDocErrors(found)
      applyError(rest)
    },
  })
  const stop = tooShort(f.password, LIMITS.password, 'Mật khẩu', f.password.length) ?? (cats.length === 0 ? 'Chọn ít nhất một ngành hàng.' : null)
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
            <input id="rg-pass" type="password" className={fieldErrors.password ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.password} value={f.password} onChange={set('password')} required maxLength={LIMITS.password.max} autoComplete="new-password" />
          </Field>
          <Count id="rg-pass-count" value={f.password} limit={LIMITS.password} count={f.password.length} />
          <Field label="Điện thoại" htmlFor="rg-phone" error={fieldErrors.phone}>
            <input id="rg-phone" className={fieldErrors.phone ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.phone} value={f.phone} onChange={set('phone')} required inputMode="tel" />
          </Field>
          <Field label="Địa chỉ lấy hàng" htmlFor="rg-pick" hint="Tỉnh/thành ở đây quyết định phí giao hàng của người mua." error={fieldErrors.pickup_address}>
            <input id="rg-pick" className={fieldErrors.pickup_address ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.pickup_address} value={f.pickup_address} onChange={set('pickup_address')} required maxLength={255} />
          </Field>
        </fieldset>
        <ApplicationFields f={f} set={set} fieldErrors={fieldErrors} cats={cats} toggle={toggle} needed={needed} docs={docs} setDoc={setDoc} docErrors={docErrors}
          docNote="Có thể nộp sau, từ trang tổng quan. Hồ sơ thiếu giấy bắt buộc sẽ được yêu cầu bổ sung." />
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
        <WhyClosed id="rg-stop" reason={stop} />
        <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="rg-stop">
          {send.isPending ? 'Đang gửi hồ sơ…' : 'Gửi hồ sơ đăng ký'}
        </button>
      </form>
    </section>
  )
}
