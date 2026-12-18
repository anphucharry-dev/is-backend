import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useBuyerApi } from '../api/buyer'
import { useAddresses } from '../api/hooks'
import type { AddressOut } from '../api/types'
import { Field } from '../components/Field'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { useFormErrors } from '../lib/useFormErrors'

const PROVINCES = ['TP. Hồ Chí Minh', 'Hà Nội', 'Đà Nẵng', 'Cần Thơ', 'Hải Phòng', 'Bình Dương', 'Đồng Nai', 'Khánh Hòa', 'Lâm Đồng', 'Thừa Thiên Huế']
const blank = { recipient_name: '', phone: '', street: '', ward: '', province: '', is_default: false }

const ADDRESS_FIELDS = ['recipient_name', 'phone', 'street', 'ward', 'province'] as const
const ADDRESS_ALIASES = { city: 'province' }

/** Add or edit one address. Used on the address page and inside checkout when the buyer has none. */
export function AddressForm({ address, onDone, onCancel }: { address?: AddressOut; onDone: (saved: AddressOut) => void; onCancel?: () => void }) {
  const call = useBuyerApi()
  const queries = useQueryClient()
  const [form, setForm] = useState(address ? { ...address } : blank)
  const { fieldErrors, unmappedErrors, generalError, clearAll, clearField, applyError } = useFormErrors({
    knownFields: ADDRESS_FIELDS,
    aliases: ADDRESS_ALIASES,
  })
  const save = useMutation({
    mutationFn: () => call<AddressOut>(address ? `/buyers/me/addresses/${address.address_id}` : '/buyers/me/addresses', { method: address ? 'PATCH' : 'POST', json: form }),
    onSuccess: (saved) => {
      clearAll()
      queries.invalidateQueries({ queryKey: ['addresses'] })
      onDone(saved)
    },
    onError: (err) => applyError(err),
  })
  const set = (key: keyof typeof blank) => (e: { target: { value: string; checked?: boolean; type?: string } }) => {
    clearField(key)
    setForm((f) => ({ ...f, [key]: e.target.type === 'checkbox' ? !!e.target.checked : e.target.value }))
  }
  function submit(e: FormEvent) {
    e.preventDefault()
    clearAll()
    save.mutate()
  }
  return (
    <form className="form" onSubmit={submit}>
      <Field label="Người nhận" htmlFor="ad-name" error={fieldErrors.recipient_name}>
        <input
          id="ad-name"
          className={fieldErrors.recipient_name ? 'border-red-500' : undefined}
          aria-invalid={!!fieldErrors.recipient_name}
          value={form.recipient_name}
          onChange={set('recipient_name')}
          required
          maxLength={100}
          autoComplete="name"
        />
      </Field>
      <Field label="Số điện thoại" htmlFor="ad-phone" hint="10 số, ví dụ 0901234567" error={fieldErrors.phone}>
        <input
          id="ad-phone"
          className={fieldErrors.phone ? 'border-red-500' : undefined}
          aria-invalid={!!fieldErrors.phone}
          value={form.phone}
          onChange={set('phone')}
          required
          inputMode="tel"
          autoComplete="tel"
        />
      </Field>
      <Field label="Số nhà, tên đường" htmlFor="ad-street" error={fieldErrors.street}>
        <input
          id="ad-street"
          className={fieldErrors.street ? 'border-red-500' : undefined}
          aria-invalid={!!fieldErrors.street}
          value={form.street}
          onChange={set('street')}
          required
          maxLength={150}
          autoComplete="address-line1"
        />
      </Field>
      <Field label="Phường/xã" htmlFor="ad-ward" error={fieldErrors.ward}>
        <input
          id="ad-ward"
          className={fieldErrors.ward ? 'border-red-500' : undefined}
          aria-invalid={!!fieldErrors.ward}
          value={form.ward}
          onChange={set('ward')}
          required
          maxLength={100}
        />
      </Field>
      <Field label="Tỉnh/thành phố" htmlFor="ad-province" hint="Phí giao hàng tính theo nơi lấy hàng của từng cửa hàng." error={fieldErrors.province}>
        <input
          id="ad-province"
          className={fieldErrors.province ? 'border-red-500' : undefined}
          aria-invalid={!!fieldErrors.province}
          list="ad-provinces"
          value={form.province}
          onChange={set('province')}
          required
          maxLength={100}
        />
        <datalist id="ad-provinces">
          {PROVINCES.map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
      </Field>
      <label className="check">
        <input type="checkbox" checked={form.is_default} onChange={set('is_default')} /> Đặt làm địa chỉ mặc định
      </label>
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
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={save.isPending}>
          {save.isPending ? 'Đang lưu…' : 'Lưu địa chỉ'}
        </button>
        {onCancel && (
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            Hủy
          </button>
        )}
      </div>
    </form>
  )
}

export function Addresses() {
  const addresses = useAddresses()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const remove = useMutation({
    mutationFn: (id: number) => call(`/buyers/me/addresses/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['addresses'] })
      toast('Đã xóa địa chỉ.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const makeDefault = useMutation({
    mutationFn: (id: number) => call(`/buyers/me/addresses/${id}`, { method: 'PATCH', json: { is_default: true } }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['addresses'] }),
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (addresses.isLoading) return <Loading />
  if (addresses.isError) return <ErrorState error={addresses.error} retry={() => addresses.refetch()} />
  const list = addresses.data ?? []
  return (
    <div className="wrap narrow">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <Link to="/tai-khoan">Tài khoản</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">Địa chỉ nhận hàng</span>
      </nav>
      <div className="results-head">
        <h1>Địa chỉ nhận hàng</h1>
        {editing === null && (
          <button type="button" className="btn btn-primary" onClick={() => setEditing('new')}>
            Thêm địa chỉ
          </button>
        )}
      </div>
      {editing === 'new' && (
        <section className="panel">
          <h2>Địa chỉ mới</h2>
          <AddressForm onDone={() => setEditing(null)} onCancel={() => setEditing(null)} />
        </section>
      )}
      {list.length === 0 && editing === null && <Empty title="Bạn chưa có địa chỉ nhận hàng">Thêm một địa chỉ để xem phí giao hàng và đặt hàng.</Empty>}
      <ul className="plain">
        {list.map((a) => (
          <li key={a.address_id} className="panel">
            {editing === a.address_id ? (
              <AddressForm address={a} onDone={() => setEditing(null)} onCancel={() => setEditing(null)} />
            ) : (
              <>
                <p>
                  <strong>{a.recipient_name}</strong> · {a.phone} {a.is_default && <span className="badge badge-vegan">Mặc định</span>}
                </p>
                <p className="muted">
                  {a.street}, {a.ward}, {a.province}
                </p>
                <div className="actions">
                  <button type="button" className="btn btn-ghost" onClick={() => setEditing(a.address_id)}>
                    Sửa
                  </button>
                  {!a.is_default && (
                    <button type="button" className="btn btn-ghost" onClick={() => makeDefault.mutate(a.address_id)} disabled={makeDefault.isPending}>
                      Đặt mặc định
                    </button>
                  )}
                  <button type="button" className="btn btn-ghost" onClick={() => window.confirm('Xóa địa chỉ này?') && remove.mutate(a.address_id)} disabled={remove.isPending}>
                    Xóa
                  </button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
