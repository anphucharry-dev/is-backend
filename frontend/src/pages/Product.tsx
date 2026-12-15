import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api, imageUrl, messageOf } from '../api/client'
import { useProduct, useReviews } from '../api/hooks'
import type { AvoidStatus, CatalogDetail } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DietBadge } from '../components/ProductCard'
import { Empty, ErrorState, Loading } from '../components/States'
import { day, STATUS_LABEL, vnd, when } from '../lib/format'

const FACE: Record<string, string> = { FRONT: 'Mặt trước', INGREDIENTS: 'Thành phần', BARCODE: 'Mã vạch', OTHER: 'Khác' }

function Stars({ value }: { value: number | null }) {
  if (value === null) return <span className="muted">Chưa có đánh giá</span>
  return (
    <span className="stars" aria-label={`${value} trên 5 sao`}>
      {'★'.repeat(Math.round(value))}
      <span className="off">{'★'.repeat(5 - Math.round(value))}</span>
    </span>
  )
}

function Gallery({ product }: { product: CatalogDetail }) {
  const ordered = [...product.images].sort((a, b) => Number(b.face === 'FRONT') - Number(a.face === 'FRONT'))
  const [current, setCurrent] = useState(0)
  if (ordered.length === 0)
    return (
      <div className="gallery">
        <div className="pimg tile large" style={{ background: '#DCEFD9' }}>
          <span>{product.category.category_name}</span>
        </div>
      </div>
    )
  const shown = ordered[Math.min(current, ordered.length - 1)]
  return (
    <div className="gallery">
      <img className="pimg large" src={imageUrl(shown.image_id)} alt={`${product.product_name}, ${FACE[shown.face] ?? shown.face}`} />
      {ordered.length > 1 && (
        <div className="thumbs">
          {ordered.map((img, i) => (
            <button key={img.image_id} type="button" className={i === current ? 'on' : ''} onClick={() => setCurrent(i)} aria-label={FACE[img.face] ?? img.face}>
              <img src={imageUrl(img.image_id)} alt="" />
              <span>{FACE[img.face] ?? img.face}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function AddToCart({ product }: { product: CatalogDetail }) {
  const { buyerToken } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const queries = useQueryClient()
  const [quantity, setQuantity] = useState(1)
  const max = Math.max(1, product.available_quantity)
  const add = useMutation({
    mutationFn: () => api(`/buyers/me/cart/items/${product.product_id}`, { method: 'PUT', token: buyerToken, json: { quantity } }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['cart'] }),
  })
  function submit() {
    if (!buyerToken) return navigate('/dang-nhap', { state: { from: location.pathname } })
    add.mutate()
  }
  if (product.available_quantity <= 0) return <p className="warn-box">Sản phẩm tạm hết hàng.</p>
  return (
    <div className="buy">
      <div className="stepper" role="group" aria-label="Số lượng">
        <button type="button" onClick={() => setQuantity((q) => Math.max(1, q - 1))} aria-label="Giảm">
          −
        </button>
        <output>{quantity}</output>
        <button type="button" onClick={() => setQuantity((q) => Math.min(max, q + 1))} aria-label="Tăng">
          +
        </button>
      </div>
      <button type="button" className="btn btn-primary" onClick={submit} disabled={add.isPending}>
        {add.isPending ? 'Đang thêm…' : 'Thêm vào giỏ'}
      </button>
      {add.isSuccess && (
        <span className="ok" role="status">
          Đã thêm. <Link to="/gio-hang">Xem giỏ hàng</Link>
        </span>
      )}
      {add.isError && (
        <span className="err" role="alert">
          {messageOf(add.error)}
        </span>
      )}
    </div>
  )
}

function Reviews({ id }: { id: number }) {
  const [page, setPage] = useState(1)
  const reviews = useReviews(id, page)
  if (reviews.isLoading) return <Loading />
  if (reviews.isError) return <ErrorState error={reviews.error} retry={() => reviews.refetch()} />
  const data = reviews.data!
  return (
    <>
      <p className="review-sum">
        <strong>{data.average === null ? '–' : data.average.toFixed(1)}</strong> <Stars value={data.average} /> <span className="muted">({data.count} đánh giá)</span>
      </p>
      {data.items.length === 0 && <Empty title="Chưa có đánh giá">Đánh giá chỉ đến từ người đã nhận hàng.</Empty>}
      <ul className="reviews">
        {data.items.map((r) => (
          <li key={r.review_id}>
            <div>
              <strong>{r.reviewer}</strong> <Stars value={r.rating} />
            </div>
            {r.comment && <p>{r.comment}</p>}
            <time className="muted" dateTime={r.created_at}>
              {when(r.created_at)}
            </time>
          </li>
        ))}
      </ul>
      {data.count > data.page_size && (
        <div className="pager">
          <button type="button" className="btn btn-ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Trước
          </button>
          <button type="button" className="btn btn-ghost" disabled={page * data.page_size >= data.count} onClick={() => setPage(page + 1)}>
            Sau
          </button>
        </div>
      )}
    </>
  )
}

export function ProductPage() {
  const id = Number(useParams().id)
  const product = useProduct(id)
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy sản phẩm" />
  if (product.isLoading) return <Loading />
  if (product.isError) {
    const gone = (product.error as { status?: number }).status === 404
    return gone ? (
      <Empty title="Sản phẩm không còn bán">
        <Link to="/tim-kiem">Xem sản phẩm khác</Link>
      </Empty>
    ) : (
      <ErrorState error={product.error} retry={() => product.refetch()} />
    )
  }
  const p = product.data!
  const statuses = [...p.avoid_statuses].sort((a, b) => Number(b.is_animal_product) - Number(a.is_animal_product) || a.item_name.localeCompare(b.item_name, 'vi'))
  return (
    <article className="detail">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link> / <Link to={`/tim-kiem?danh-muc=${p.category.category_id}`}>{p.category.category_name}</Link>
      </nav>
      <div className="detail-top">
        <Gallery product={p} />
        <div className="detail-info">
          <DietBadge diet={p.diet_type} />
          <h1>{p.product_name}</h1>
          <p className="muted">{[p.brand, p.pack_size].filter(Boolean).join(' · ')}</p>
          <p className="detail-price">{vnd(p.current_price)}</p>
          <p>
            Bán bởi <strong>{p.shop.shop_name}</strong>
          </p>
          {p.may_contain.length > 0 && <p className="warn-box">Có thể chứa: {p.may_contain.join(', ')}</p>}
          <AddToCart product={p} />
          <dl className="facts">
            <dt>Còn lại</dt>
            <dd>{p.available_quantity} sản phẩm</dd>
            <dt>Hạn dùng gần nhất</dt>
            <dd>{day(p.earliest_expiry_date)}</dd>
            <dt>Đánh giá</dt>
            <dd>
              <Stars value={p.review_average} /> <span className="muted">({p.review_count})</span>
            </dd>
          </dl>
        </div>
      </div>

      <section className="panel" aria-labelledby="decl">
        <h2 id="decl">Bảng khai báo nguyên liệu</h2>
        <p className="muted">Do cửa hàng khai và được kiểm duyệt đối chiếu với ảnh nhãn.</p>
        <div className="table-wrap">
          <table className="decl">
            <thead>
              <tr>
                <th scope="col">Nguyên liệu</th>
                <th scope="col">Khai báo</th>
              </tr>
            </thead>
            <tbody>
              {statuses.map((s) => (
                <tr key={s.avoid_item_id}>
                  <th scope="row">
                    {s.item_name} {s.is_animal_product && <span className="muted">(động vật)</span>}
                  </th>
                  <td>
                    <span className={`chip chip-${s.status.toLowerCase()}`}>{STATUS_LABEL[s.status as AvoidStatus] ?? s.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="ing">
        <h2 id="ing">Thành phần và lưu ý</h2>
        <p>{p.ingredients_text}</p>
        {p.warnings_text && <p className="warn-box">{p.warnings_text}</p>}
        <dl className="facts wide">
          <dt>Bảo quản</dt>
          <dd>{p.storage_instructions}</dd>
          <dt>Nhà sản xuất</dt>
          <dd>{p.manufacturer}</dd>
          <dt>Xuất xứ</dt>
          <dd>{p.origin}</dd>
          {p.barcode && (
            <>
              <dt>Mã vạch</dt>
              <dd>{p.barcode}</dd>
            </>
          )}
        </dl>
      </section>

      {p.verified_documents.length > 0 && (
        <section className="panel" aria-labelledby="docs">
          <h2 id="docs">Giấy tờ đã được xác minh</h2>
          <ul className="docs">
            {p.verified_documents.map((d, i) => (
              <li key={i}>
                <strong>{d.type_name}</strong>
                <span className="muted">
                  {d.issuer}
                  {d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''} · kiểm tra {when(d.checked_at)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel" aria-labelledby="rev">
        <h2 id="rev">Đánh giá</h2>
        <Reviews id={p.product_id} />
      </section>
    </article>
  )
}
