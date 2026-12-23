import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useAuth } from '../auth/AuthContext'

type Tab = 'buyer' | 'seller' | 'staff'

export function Login() {
  const { buyerToken, sellerToken, loginBuyer, loginSeller, loginStaff, expired } = useAuth()
  const navigate = useNavigate()
  const state = useLocation().state as { from?: string; staff?: boolean } | null
  const from = state?.from ?? '/'
  const [tab, setTab] = useState<Tab>(state?.staff ? 'staff' : 'buyer')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: () =>
      tab === 'buyer'
        ? loginBuyer(email.trim(), password)
        : tab === 'seller'
          ? loginSeller(email.trim(), password)
          : loginStaff(email.trim(), password),
    onSuccess: () => {
      navigate(tab === 'buyer' ? from : tab === 'seller' ? '/ban-hang' : state?.staff && from.startsWith('/admin') ? from : '/admin', { replace: true })
    },
  })
  if (buyerToken && tab === 'buyer' && !login.isPending) return <Navigate to={from} replace />
  if (sellerToken && tab === 'seller' && !login.isPending) return <Navigate to="/ban-hang" replace />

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
      {expired === tab.toUpperCase() && <p className="notice" role="status">Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.</p>}
      <div className="tabs" role="tablist" aria-label="Loại tài khoản">
        <button type="button" role="tab" aria-selected={tab === 'buyer'} className={tab === 'buyer' ? 'on' : ''} onClick={() => switchTab('buyer')}>
          Khách hàng
        </button>
        <button type="button" role="tab" aria-selected={tab === 'seller'} className={tab === 'seller' ? 'on' : ''} onClick={() => switchTab('seller')}>
          Người bán
        </button>
        <button type="button" role="tab" aria-selected={tab === 'staff'} className={tab === 'staff' ? 'on' : ''} onClick={() => switchTab('staff')}>
          Nhân viên
        </button>
      </div>
      {(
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
