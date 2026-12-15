import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useAuth } from '../auth/AuthContext'

type Tab = 'buyer' | 'staff'

export function Login() {
  const { buyerToken, loginBuyer, checkStaff } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/'
  const [tab, setTab] = useState<Tab>('buyer')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: () => (tab === 'buyer' ? loginBuyer(email, password) : checkStaff(email, password)),
    onSuccess: () => {
      if (tab === 'buyer') navigate(from, { replace: true })
    },
  })
  if (buyerToken && tab === 'buyer' && !login.isPending) return <Navigate to={from} replace />

  function submit(e: FormEvent) {
    e.preventDefault()
    login.mutate()
  }
  function switchTab(next: Tab) {
    setTab(next)
    login.reset()
  }

  return (
    <section className="auth card-lg">
      <h1>Đăng nhập</h1>
      <div className="tabs" role="tablist" aria-label="Loại tài khoản">
        <button type="button" role="tab" aria-selected={tab === 'buyer'} className={tab === 'buyer' ? 'on' : ''} onClick={() => switchTab('buyer')}>
          Khách hàng
        </button>
        <button type="button" role="tab" aria-selected={tab === 'staff'} className={tab === 'staff' ? 'on' : ''} onClick={() => switchTab('staff')}>
          Nhân viên
        </button>
      </div>
      {tab === 'staff' && login.isSuccess ? (
        <div className="state" role="status">
          <strong>Khu quản trị đang xây dựng</strong>
          <span className="muted">Đăng nhập nhân viên thành công, nhưng trang quản trị chưa có trong bản này.</span>
        </div>
      ) : (
        <form onSubmit={submit} className="form" noValidate>
          <label>
            Email
            <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>
            Mật khẩu
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          {login.isError && (
            <p className="err" role="alert">
              {messageOf(login.error)}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={login.isPending || !email || !password}>
            {login.isPending ? 'Đang đăng nhập…' : 'Đăng nhập'}
          </button>
        </form>
      )}
      {tab === 'buyer' && (
        <p className="muted center">
          Chưa có tài khoản? <Link to="/dang-ky">Đăng ký khách hàng</Link>
        </p>
      )}
    </section>
  )
}
