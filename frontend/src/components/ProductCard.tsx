import { Link } from 'react-router-dom'
import { imageUrl } from '../api/client'
import type { CatalogItem } from '../api/types'
import { vnd } from '../lib/format'
import { AddControl } from './AddControl'

const TILES = ['#DCEFD9', '#FBEBBE', '#F6D9C8', '#D3E6EF', '#E4DAF0', '#F3DADA']

type ImageItem = Pick<CatalogItem, 'front_image_id' | 'category' | 'product_name' | 'pack_size'> & { display_image_id?: number | null }

/** The product photo when there is one, else the front label; otherwise a flat tile naming the category and pack size. */
export function ProductImage({ item, large }: { item: ImageItem; large?: boolean }) {
  const cls = `pimg${large ? ' large' : ''}`
  const shown = item.display_image_id ?? item.front_image_id
  if (shown) return <img className={cls} src={imageUrl(shown)} alt={item.product_name} loading="lazy" />
  return (
    <div className={`${cls} tile`} style={{ background: TILES[item.category.category_id % TILES.length] }} role="img" aria-label={item.product_name}>
      <b>{item.category.category_name}</b>
      <span>{item.pack_size}</span>
    </div>
  )
}

/** The one declaration badge of a card, plus "Có thể chứa" when the shop says so. */
export function Declaration({ item }: { item: Pick<CatalogItem, 'is_vegan' | 'diet_type' | 'may_contain'> }) {
  return (
    <>
      <span className={`badge ${item.is_vegan ? 'badge-vegan' : 'badge-veg'}`}>{item.is_vegan ? 'Thuần chay' : item.diet_type === 'VEGAN' ? 'Chưa đủ khai báo thuần chay' : 'Chay'}</span>
      {item.may_contain.length > 0 && <span className="badge badge-warn">Có thể chứa: {item.may_contain.join(', ')}</span>}
    </>
  )
}

export function ProductCard({ item, tag }: { item: CatalogItem; tag?: string }) {
  return (
    <article className="pcard">
      <Link to={`/san-pham/${item.product_id}`} className="pcard-link">
        <div className="pimg-wrap">
          <ProductImage item={item} />
          {tag && <span className="match-tag">{tag}</span>}
        </div>
        <h3>{item.product_name}</h3>
        <p className="pack">{item.pack_size}</p>
        <p className="price">{vnd(item.current_price)}</p>
        <p className="shop">{item.shop.shop_name}</p>
        <div className="badges">
          <Declaration item={item} />
        </div>
        {item.sold_count > 0 && <p className="sold">Đã bán {item.sold_count}</p>}
      </Link>
      <div className="pcard-add">
        <AddControl productId={item.product_id} label="Thêm vào giỏ" />
      </div>
    </article>
  )
}
