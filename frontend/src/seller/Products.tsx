import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useAttachPhotos, useShop, useShopProducts, useSellerApi } from '../api/seller'
import type { SellerProductDetail } from '../api/types'
import { Field } from '../components/Field'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd } from '../lib/format'
import { purchaseBlock, reviewStatus } from '../lib/labels'
import { cleanVersion } from './cleanVersion'
import type { ScanPhotos } from './LabelScan'
import { ProductThumb } from './ProductThumb'
import { PriceField, useHighPrice } from './PriceField'
import { blankVersion, VersionForm, type VersionValues } from './VersionForm'

export function ShopProducts() {
  const products = useShopProducts()
  if (products.isLoading) return <Loading />
  if (products.isError) return <ErrorState error={products.error} retry={() => products.refetch()} />
  const list = products.data ?? []
  return (
    <div className="wrap">
      <div className="results-head">
        <h1>Sản phẩm của cửa hàng</h1>
        <Link className="btn btn-primary" to="/ban-hang/san-pham/moi">Thêm sản phẩm</Link>
      </div>
      {list.length === 0 && <Empty title="Cửa hàng chưa có sản phẩm">Thêm sản phẩm, nộp bản khai báo để nhân viên duyệt, rồi nhập lô hàng để bán.</Empty>}
      <ul className="plain">
        {list.map((p) => (
          <li key={p.product_id} className="panel with-thumb">
            <ProductThumb imageId={p.thumbnail_image_id} />
            <div>
            <div className="order-head">
              <Link to={`/ban-hang/san-pham/${p.product_id}`}><b>{p.latest_version.product_name}</b></Link>
              <span className="status">{p.is_purchasable ? 'Đang bán' : 'Chưa bán được'}</span>
            </div>
            <p className="muted">
              {p.category.category_name} · {vnd(p.current_price)} · phiên bản {p.latest_version.version_no} ({reviewStatus(p.latest_version.review_status)}) · còn {p.available_quantity}
            </p>
            {!p.is_purchasable && p.purchase_blocks.length > 0 && (
              <p className="flag flag-warn">{p.purchase_blocks.map((b) => purchaseBlock(b)).join('; ')}</p>
            )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function NewProduct() {
  const shop = useShop()
  const call = useSellerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [category, setCategory] = useState('')
  const [price, setPrice] = useState('')
  const high = useHighPrice(price)
  const attach = useAttachPhotos()
  const toast = useToast()
  const create = useMutation({
    mutationFn: async ({ v, photos }: { v: VersionValues; photos: ScanPhotos }) => {
      const p = await call<SellerProductDetail>('/sellers/me/products', { method: 'POST', json: { category_id: Number(category), current_price: Number(price), version: cleanVersion(v) } })
      // The product exists now: a photo that fails must not make the seller create it again.
      await attach(p.latest_version.version_id, photos).catch((e) => toast(`Đã tạo sản phẩm nhưng chưa gắn được ảnh nhãn: ${messageOf(e)}`, 'error'))
      return p
    },
    onSuccess: (p) => {
      queries.invalidateQueries({ queryKey: ['seller', 'products'] })
      navigate(`/ban-hang/san-pham/${p.product_id}`, { replace: true })
    },
  })
  if (shop.isLoading) return <Loading />
  const cats = shop.data?.granted_categories ?? []
  return (
    <div className="wrap narrow">
      <h1>Thêm sản phẩm</h1>
      {cats.length === 0 ? (
        <Empty title="Cửa hàng chưa được cấp ngành hàng nào">Sản phẩm chỉ thêm được trong ngành hàng đã được duyệt cho cửa hàng.</Empty>
      ) : (
        <div className="panel">
          <VersionForm initial={blankVersion} submitLabel="Tạo sản phẩm (bản nháp)" pending={create.isPending} error={create.error}
            onSubmit={(v, photos) => high.check(Number(category), null, () => create.mutate({ v, photos }))} after={high.question}
            before={
              <>
                <Field label="Ngành hàng" htmlFor="np-cat">
                  <select id="np-cat" value={category} onChange={(e) => setCategory(e.target.value)} required>
                    <option value="">Chọn ngành hàng</option>
                    {cats.map((c) => (<option key={c.category_id} value={c.category_id}>{c.category_name}</option>))}
                  </select>
                </Field>
                <PriceField id="np-price" label="Giá bán (đồng)" value={price} onChange={setPrice} required />
              </>
            } />
        </div>
      )}
    </div>
  )
}
