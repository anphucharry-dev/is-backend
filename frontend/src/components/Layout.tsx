import { useState, type FormEvent } from 'react'
import { Link, Outlet, useNavigate, useSearchParams } from 'react-router-dom'
import { useCart, useMe } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { CategoryRail } from './CategoryRail'
import { DietBar } from './DietBar'
import { ImageSearchDialog } from './ImageSearch'

function Logo() {
  return (
    <Link to="/" className="logo" aria-label="Sàn Chay, trang chủ">
      <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="9" fill="#FFD23F" />
        <path d="M9 22c0-8 6-13 14-13 0 8-5 14-13 14z" fill="#0B6B3A" />
        <path d="M9 23c3-5 6-8 10-10" stroke="#FFD23F" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      </svg>
      <span>Sàn Chay</span>
    </Link>
  )
}

function SearchBar({ onCamera }: { onCamera: () => void }) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [text, setText] = useState(params.get('q') ?? '')
  function submit(e: FormEvent) {
    e.preventDefault()
    const query = new URLSearchParams()
    if (text.trim()) query.set('q', text.trim())
    navigate(`/tim-kiem${query.size ? `?${query}` : ''}`)
  }
  return (
    <form className="searchbar" role="search" onSubmit={submit}>
      <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Tìm đồ chay: nước tương, nấm, đậu hũ…" aria-label="Tìm sản phẩm" maxLength={100} />
      <button type="button" className="cam" onClick={onCamera} aria-label="Tìm bằng ảnh" title="Tìm bằng ảnh">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 8h3l1.5-2h7L17 8h3v11H4z" />
          <circle cx="12" cy="13" r="3.5" />
        </svg>
      </button>
      <button type="submit" className="go">
        Tìm
      </button>
    </form>
  )
}

export function Layout() {
  const { buyerToken, logout } = useAuth()
  const me = useMe()
  const cart = useCart()
  const [camera, setCamera] = useState(false)
  const count = cart.data?.item_count ?? 0
  return (
    <>
      <header className="header">
        <div className="header-in">
          <Logo />
          <SearchBar onCamera={() => setCamera(true)} />
          <nav className="header-links" aria-label="Tài khoản">
            {buyerToken ? (
              <>
                <Link to="/tai-khoan" className="hlink">
                  {me.data?.full_name ?? 'Tài khoản'}
                </Link>
                <button type="button" className="hlink as-link" onClick={logout}>
                  Đăng xuất
                </button>
              </>
            ) : (
              <Link to="/dang-nhap" className="hlink">
                Đăng nhập
              </Link>
            )}
            <Link to="/gio-hang" className="hlink cartlink" aria-label={`Giỏ hàng, ${count} sản phẩm`}>
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M3 4h2.2l2 11h10.2l2-8H6.4" />
                <circle cx="9" cy="19" r="1.4" />
                <circle cx="17" cy="19" r="1.4" />
              </svg>
              {count > 0 && <span className="badge-count">{count}</span>}
            </Link>
          </nav>
        </div>
      </header>
      <DietBar />
      <div className="page">
        <CategoryRail />
        <main className="content" id="main">
          <Outlet />
        </main>
      </div>
      <footer className="footer">
        <div className="footer-in">
          <strong>Sàn Chay</strong>
          <span>Dữ liệu mô phỏng: sản phẩm, cửa hàng và giấy tờ chỉ dùng để trình diễn, không phải hàng thật.</span>
        </div>
      </footer>
      {camera && <ImageSearchDialog onClose={() => setCamera(false)} />}
    </>
  )
}
