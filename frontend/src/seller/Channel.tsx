import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useMe } from '../api/hooks'
import { messageOf } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Field } from '../components/Field'

/** Entry to the seller side: register a shop, or switch to an existing shop by typing ITS password once. */
export function Channel() {
  const { sellerToken, loginSeller, buyerToken, expired } = useAuth()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/ban-hang'
  const me = useMe()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const typed = email || me.data?.email || ''
  const login = useMutation({
    mutationFn: () => loginSeller(typed.trim(), password),
    onSuccess: () => navigate(from, { replace: true }),
  })
  if (sellerToken) return <Navigate to={from} replace />
  function submit(e: FormEvent) {
    e.preventDefault()
    login.mutate()
  }
  return (
    <section className="seller wrap narrow">
      <h1>Kênh người bán</h1>
      {expired === 'SELLER' && <p className="notice" role="status">Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.</p>}
      <div className="panel">
        <h2>Đăng nhập cửa hàng</h2>
        <p className="muted">Tài khoản người bán là tài khoản riêng. Nhập mật khẩu của cửa hàng để chuyển sang kênh người bán.</p>
        <form className="form" onSubmit={submit}>
          <Field label="Email cửa hàng" htmlFor="sl-email">
            <input id="sl-email" type="email" value={typed} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
          </Field>
          <Field label="Mật khẩu cửa hàng" htmlFor="sl-pass">
            <input id="sl-pass" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
          </Field>
          {login.isError && (
            <p className="err" role="alert">
              {messageOf(login.error)}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={login.isPending || !typed || !password}>
            {login.isPending ? 'Đang kiểm tra…' : 'Vào kênh người bán'}
          </button>
        </form>
      </div>
      <div className="panel">
        <h2>Chưa có cửa hàng?</h2>
        <p className="muted">Gửi hồ sơ đăng ký bán hàng. Nhân viên sẽ xem xét hồ sơ trước khi cửa hàng được bán.</p>
        <Link className="btn btn-ghost" to="/ban-hang/dang-ky">
          Trở thành người bán
        </Link>
        {!buyerToken && <p className="muted">Bạn không cần đăng nhập tài khoản mua hàng để đăng ký cửa hàng.</p>}
      </div>
    </section>
  )
}
