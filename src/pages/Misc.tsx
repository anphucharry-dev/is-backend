import { Link } from 'react-router-dom'
import { useMe } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { Empty, ErrorState, Loading } from '../components/States'

export function Account() {
  const me = useMe()
  const { logout } = useAuth()
  if (me.isLoading) return <Loading />
  if (me.isError) return <ErrorState error={me.error} retry={() => me.refetch()} />
  const b = me.data!
  return (
    <section className="panel wrap">
      <h1>Tài khoản</h1>
      <dl className="facts wide">
        <dt>Họ và tên</dt>
        <dd>{b.full_name}</dd>
        <dt>Email</dt>
        <dd>{b.email}</dd>
        <dt>Điện thoại</dt>
        <dd>{b.phone ?? 'Chưa có'}</dd>
      </dl>
      <button type="button" className="btn btn-ghost" onClick={logout}>
        Đăng xuất
      </button>
    </section>
  )
}

export function ComingNext({ title }: { title: string }) {
  return (
    <Empty title={`${title} sẽ có ở bước tiếp theo`}>
      <Link to="/tim-kiem">Tiếp tục xem sản phẩm</Link>
    </Empty>
  )
}

export function NotFound() {
  return (
    <Empty title="Không tìm thấy trang này">
      <Link to="/">Về trang chủ</Link>
    </Empty>
  )
}
