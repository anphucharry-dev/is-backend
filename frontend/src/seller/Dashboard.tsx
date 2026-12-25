import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useSellerQuery, useShop, useShopBadges } from '../api/seller'
import type { ApplicationOut, SellerDocumentOut } from '../api/types'
import { ErrorState, Loading } from '../components/States'
import { day, when } from '../lib/format'
import { applicationStatus, categoryState, checkStatus, decisionType, sellingStatus } from '../lib/labels'
import { ResubmitForm } from './ResubmitForm'

export function Dashboard() {
  const [sending, setSending] = useState(false)
  const [ask, setAsk] = useState<number | null>(null)
  const shop = useShop()
  const rounds = useSellerQuery<ApplicationOut[]>(['applications'], '/sellers/me/applications')
  const papers = useShopBadges().data?.papers ?? []
  const docs = useSellerQuery<SellerDocumentOut[]>(['documents'], '/sellers/me/documents')
  if (shop.isLoading) return <Loading />
  if (shop.isError) return <ErrorState error={shop.error} retry={() => shop.refetch()} />
  const s = shop.data
  if (!s) return null
  const held = s.granted_categories.map((c) => c.category_id)
  const missingDocTypes = s.missing_document_types ?? []
  const latest = [...(rounds.data ?? [])].sort((a, b) => b.round_no - a.round_no)[0]
  // Only the papers attached to this application round; product papers belong on the product pages.
  const roundDocs = (docs.data ?? []).filter((d) => latest && d.application_id === latest.application_id)
  // A new round is possible after "Cần bổ sung" or a refusal, and while papers left out at sign-up are still missing
  // or one is about to run out.
  const canResubmit = !!latest && (['NEED_MORE', 'REJECTED'].includes(latest.status) || (latest.status === 'PENDING' && missingDocTypes.length > 0) || (latest.status === 'APPROVED' && papers.length > 0))
  return (
    <div className="wrap">
      <h1>Tổng quan cửa hàng</h1>
      {s.selling_status !== 'ACTIVE' && <p className="notice">Cửa hàng chưa ở trạng thái hoạt động: {sellingStatus(s.selling_status)}. Sản phẩm chỉ hiển thị cho người mua khi cửa hàng đang hoạt động.</p>}
      {s.suspension && (
        <p className="flag flag-bad" role="status">
          <b>{s.suspension.decision_type === 'SUSPEND' ? 'Cửa hàng bị đình chỉ' : 'Cửa hàng tự động tạm ngưng'}</b> lúc {when(s.suspension.decided_at)}. <span className="user-text">Lý do: {s.suspension.reason}</span> Đơn đang mở vẫn cần cửa hàng xử lý tiếp.
        </p>
      )}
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
            <dt>Đăng ký lúc</dt><dd>{when(s.registered_at)}</dd>
          </dl>
          <h3>Ngành hàng</h3>
          {s.category_standing.length === 0 ? <p className="muted">Chưa xin ngành hàng nào.</p> : (
            <ul className="plain">
              {s.category_standing.map((c) => (
                <li key={c.category_id} className="scope-row">
                  <span>{c.category_name}</span>
                  <span className={`status ${c.state === 'GRANTED' ? '' : c.state === 'PENDING' ? 'status-wait' : 'status-cancelled'}`}>{categoryState(c.state)}</span>
                  {c.reason && <p className="err user-text scope-reason">Lý do: {c.reason}</p>}
                  {c.can_ask_again && (
                    <button type="button" className="linklike scope-reason" onClick={() => { setAsk(c.category_id); setSending(true) }} aria-label={`Xin lại ngành hàng ${c.category_name}`}>Xin lại</button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2>Hồ sơ đăng ký</h2>
          {latest ? (
            <>
              <p>
                Vòng {latest.round_no}: <b>{applicationStatus(latest.status)}</b> · nộp {when(latest.submitted_at)}
              </p>
              {latest.decisions.map((d, i) => (
                <p key={i} className="flag flag-warn"><b>{decisionType(d.decision_type)}:</b> {d.reason}</p>
              ))}
            </>
          ) : (
            <p className="muted">Chưa có hồ sơ.</p>
          )}
          {missingDocTypes.length > 0 && (
            <p className="flag flag-warn">Còn thiếu giấy tờ bắt buộc: {missingDocTypes.map((m) => m.type_name).join('; ')}.</p>
          )}
          {papers.map((p) => (
            <p key={p.type_name} className={`flag ${p.expired ? 'flag-bad' : 'flag-warn'}`}>
              {p.type_name}: {p.expired ? 'đã hết hạn' : 'sắp hết hạn'} ({day(p.expiry_date)}). Nộp bản mới bằng hồ sơ bổ sung.
            </p>
          ))}
          <h3>Giấy tờ trong hồ sơ</h3>
          {roundDocs.length === 0 ? (
            <p className="muted">Hồ sơ này chưa kèm giấy tờ nào.</p>
          ) : (
            <ul className="plain">
              {roundDocs.map((d) => (
                <li key={d.document_id}>
                  {d.type_name} · <span className="muted">{checkStatus(d.check_status)}{d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''}</span>
                  {d.check_reason && <span className="err"> · Lý do: {d.check_reason}</span>}
                </li>
              ))}
            </ul>
          )}
          {canResubmit && !sending && (
            <button type="button" className="btn btn-primary" onClick={() => { setAsk(null); setSending(true) }}>Nộp hồ sơ bổ sung</button>
          )}
        </section>
      </div>
      {sending && latest && (
        <section className="panel" aria-labelledby="resubmit-title">
          <h2 id="resubmit-title">Hồ sơ bổ sung (vòng {latest.round_no + 1})</h2>
          {latest.status === 'PENDING' && <p className="flag flag-warn">Vòng {latest.round_no} đang chờ duyệt. Hồ sơ mới sẽ thay cho vòng đó.</p>}
          {held.length > 0 && <p className="muted">Ngành hàng đang được bán vẫn bán bình thường trong lúc chờ duyệt.</p>}
          <ResubmitForm key={`${latest.application_id}-${ask}`} latest={latest} held={held} ask={ask} onDone={() => { setSending(false); setAsk(null) }} />
        </section>
      )}
      <p>
        <Link className="btn btn-primary" to="/ban-hang/san-pham">Quản lý sản phẩm</Link>
      </p>
    </div>
  )
}
