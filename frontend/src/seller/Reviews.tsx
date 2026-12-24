import { useState } from 'react'
import { useSellerQuery, useShopProducts } from '../api/seller'
import type { SellerReviewPage } from '../api/types'
import { Pager } from '../components/Pager'
import { Stars } from '../components/Stars'
import { Empty, ErrorState, Loading } from '../components/States'
import { when } from '../lib/format'

const SIZE = 10

/** Reviews of the shop's own products. Read only: a shop cannot answer or remove one. */
export function ShopReviews() {
  const [product, setProduct] = useState('')
  const [rating, setRating] = useState('')
  const [page, setPage] = useState(1)
  const products = useShopProducts()
  const query = new URLSearchParams({ page: String(page), page_size: String(SIZE), ...(product && { product_id: product }), ...(rating && { rating }) })
  const reviews = useSellerQuery<SellerReviewPage>(['reviews', product, rating, page], `/sellers/me/reviews?${query}`)
  const choose = (set: (v: string) => void) => (v: string) => { set(v); setPage(1) }
  const data = reviews.data
  const most = data ? Math.max(1, ...Object.values(data.stars)) : 1
  return (
    <div className="wrap narrow">
      <h1>Đánh giá của người mua</h1>
      <div className="filters-row">
        <label className="inline-field">
          Sản phẩm{' '}
          <select value={product} onChange={(e) => choose(setProduct)(e.target.value)}>
            <option value="">Tất cả sản phẩm</option>
            {(products.data ?? []).map((p) => <option key={p.product_id} value={p.product_id}>{p.latest_version.product_name}</option>)}
          </select>
        </label>
        <label className="inline-field">
          Số sao{' '}
          <select value={rating} onChange={(e) => choose(setRating)(e.target.value)}>
            <option value="">Tất cả</option>
            {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} sao</option>)}
          </select>
        </label>
      </div>
      {reviews.isLoading && <Loading />}
      {reviews.isError && <ErrorState error={reviews.error} retry={() => reviews.refetch()} />}
      {data && data.count === 0 && <Empty title={product ? 'Sản phẩm này chưa có đánh giá' : 'Cửa hàng chưa có đánh giá nào'}>Người mua đánh giá được sau khi xác nhận đã nhận hàng.</Empty>}
      {data && data.count > 0 && (
        <>
          <section className="panel rating-sum" aria-label="Tổng hợp đánh giá">
            <div>
              <strong>{data.average!.toLocaleString('vi-VN')}</strong> <Stars value={data.average} />
              <p className="muted">{data.count} đánh giá</p>
            </div>
            <ul className="plain star-bars">
              {[5, 4, 3, 2, 1].map((n) => (
                <li key={n}>
                  <span>{n} sao</span>
                  <span className="bar" aria-hidden><span style={{ width: `${((data.stars[n] ?? 0) / most) * 100}%` }} /></span>
                  <b>{data.stars[n] ?? 0}</b>
                </li>
              ))}
            </ul>
          </section>
          {data.items.length === 0 && <Empty title={`Chưa có đánh giá ${rating} sao`} />}
          <ul className="plain">
            {data.items.map((r) => (
              <li key={r.review_id} className="panel">
                <div className="order-head"><b>{r.product_name}</b><Stars value={r.rating} /></div>
                <p className="muted">{r.reviewer} · {when(r.created_at)}</p>
                {r.comment ? <p className="user-text">{r.comment}</p> : <p className="muted">Không có nhận xét.</p>}
              </li>
            ))}
          </ul>
          <Pager page={page} pageSize={SIZE} total={data.matching} onPage={setPage} />
        </>
      )}
    </div>
  )
}
