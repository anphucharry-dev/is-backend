import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, ApiError, messageOf } from '../api/client'
import { useAuth } from '../auth/AuthContext'

export function Register() {
  const { loginBuyer } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', password: '' })
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const register = useMutation({
    mutationFn: async () => {
      await api('/buyers', { method: 'POST', json: { ...form, phone: form.phone.trim() || null } })
      await loginBuyer(form.email, form.password)
    },
    onSuccess: () => navigate('/', { replace: true }),
  })
  const fieldErrors =
    register.error instanceof ApiError && register.error.code === 'VALIDATION_ERROR'
      ? ((register.error.details as { field?: string; message?: string }[] | undefined) ?? [])
      : []
  function submit(e: FormEvent) {
    e.preventDefault()
    register.mutate()
  }
  return (
    <section className="auth card-lg">
      <h1>Đăng ký khách hàng</h1>
      <form onSubmit={submit} className="form" noValidate>
        <label>
          Họ và tên
          <input value={form.full_name} onChange={set('full_name')} autoComplete="name" required />
        </label>
        <label>
          Email
          <input type="email" value={form.email} onChange={set('email')} autoComplete="email" required />
        </label>
        <label>
          Số điện thoại <span className="muted">(không bắt buộc)</span>
          <input type="tel" value={form.phone} onChange={set('phone')} autoComplete="tel" placeholder="0901234567" />
        </label>
        <label>
          Mật khẩu
          <input type="password" value={form.password} onChange={set('password')} autoComplete="new-password" minLength={8} required />
          <small className="muted">Ít nhất 8 ký tự.</small>
        </label>
        {register.isError && (
          <div className="err" role="alert">
            <p>{messageOf(register.error)}</p>
            {fieldErrors.length > 0 && (
              <ul>
                {fieldErrors.map((f, i) => (
                  <li key={i}>{[f.field, f.message].filter(Boolean).join(': ')}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <button type="submit" className="btn btn-primary" disabled={register.isPending || !form.full_name || !form.email || form.password.length < 8}>
          {register.isPending ? 'Đang tạo tài khoản…' : 'Tạo tài khoản'}
        </button>
      </form>
      <p className="muted center">
        Đã có tài khoản? <Link to="/dang-nhap">Đăng nhập</Link>
      </p>
    </section>
  )
}
