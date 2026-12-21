import { Link } from 'react-router-dom'
import { useSellerQuery, useShop } from '../api/seller'
import type { ApplicationOut, SellerDocumentOut } from '../api/types'
import { ErrorState, Loading } from '../components/States'
import { day, when } from '../lib/format'
import { applicationStatus, checkStatus, sellingStatus } from '../lib/labels'

export function Dashboard() {
  const shop = useShop()
  const rounds = useSellerQuery<ApplicationOut[]>(['applications'], '/sellers/me/applications')
  const docs = useSellerQuery<SellerDocumentOut[]>(['documents'], '/sellers/me/documents')
  if (shop.isLoading) return <Loading />
  if (shop.isError) return <ErrorState error={shop.error} retry={() => shop.refetch()} />
  const s = shop.data
  if (!s) return null
  const grantedCategories = s.granted_categories ?? []
  const missingDocTypes = s.missing_document_types ?? []
  const latest = [...(rounds.data ?? [])].sort((a, b) => b.round_no - a.round_no)[0]
  // Only the papers attached to this application round; product papers belong on the product pages.
  const roundDocs = (docs.data ?? []).filter((d) => latest && d.application_id === latest.application_id)
  return (
    <div className="wrap">
      <h1>Tổng quan cửa hàng</h1>
      {s.selling_status !== 'ACTIVE' && <p className="notice">Cửa hàng chưa ở trạng thái hoạt động: {sellingStatus(s.selling_status)}. Sản phẩm chỉ hiển thị cho người mua khi cửa hàng đang hoạt động.</p>}
      <div className="two-col">
        <section className="panel">
          <h2>Thông tin cửa hàng</h2>
          <dl className="facts wide">
            <dt>Tên cửa hàng</dt><dd>{s.shop_name}</dd>
            <dt>Email</dt><dd>{s.email}</dd>
            <dt>Điện thoại</dt><dd>{s.phone}</dd>
            <dt>Nơi lấy hàng</dt><dd>{s.pickup_address}</dd>
            <dt>Pháp nhân</dt><dd>{s.legal_name ?? 'Chưa có'}</dd>
            <dt>Mã số thuế</dt><dd>{s.tax_code ?? 'Chưa có'}</dd>
            <dt>Ngành hàng được bán</dt>
            <dd>{grantedCategories.length ? grantedCategories.map((c) => c.category_name).join(', ') : 'Chưa được cấp ngành hàng nào'}</dd>
            <dt>Đăng ký lúc</dt><dd>{when(s.registered_at)}</dd>
          </dl>
        </section>
        <section className="panel">
          <h2>Hồ sơ đăng ký</h2>
          {latest ? (
            <>
              <p>
                Vòng {latest.round_no}: <b>{applicationStatus(latest.status)}</b> · nộp {when(latest.submitted_at)}
              </p>
              {latest.decisions.map((d, i) => (
                <p key={i} className="muted">{d.reason}</p>
              ))}
            </>
          ) : (
            <p className="muted">Chưa có hồ sơ.</p>
          )}
          {missingDocTypes.length > 0 && (
            <p className="flag flag-warn">Còn thiếu giấy tờ bắt buộc: {missingDocTypes.map((m) => m.type_name).join('; ')}.</p>
          )}
          <h3>Giấy tờ trong hồ sơ</h3>
          {roundDocs.length === 0 ? (
            <p className="muted">Hồ sơ này chưa kèm giấy tờ nào.</p>
          ) : (
            <ul className="plain">
              {roundDocs.map((d) => (
                <li key={d.document_id}>
                  {d.type_name} · <span className="muted">{checkStatus(d.check_status)}{d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <p>
        <Link className="btn btn-primary" to="/ban-hang/san-pham">Quản lý sản phẩm</Link>
      </p>
    </div>
  )
}
