import { Link } from 'react-router-dom'
import { imageUrl } from '../api/client'
import type { CatalogItem } from '../api/types'
import { DIET_LABEL, vnd } from '../lib/format'
import { AddControl } from './AddControl'

const TILES = ['#DCEFD9', '#FBEBBE', '#F6D9C8', '#D3E6EF', '#E4DAF0', '#F3DADA']

export function DietBadge({ diet }: { diet: string }) {
  return <span className={`badge ${diet === 'VEGAN' ? 'badge-vegan' : 'badge-veg'}`}>{DIET_LABEL[diet] ?? diet}</span>
}

type ImageItem = Pick<CatalogItem, 'front_image_id' | 'category' | 'product_name' | 'pack_size'>

/** The front label when there is one; otherwise a flat tile naming the category and pack size. */
export function ProductImage({ item, large }: { item: ImageItem; large?: boolean }) {
  const cls = `pimg${large ? ' large' : ''}`
  if (item.front_image_id) return <img className={cls} src={imageUrl(item.front_image_id)} alt={item.product_name} loading="lazy" />
  return (
    <div className={`${cls} tile`} style={{ background: TILES[item.category.category_id % TILES.length] }} role="img" aria-label={item.product_name}>
      <b>{item.category.category_name}</b>
      <span>{item.pack_size}</span>
    </div>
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
        <p className={`diet ${item.diet_type === 'VEGAN' ? 'vegan' : 'veg'}`}>{item.diet_type === 'VEGAN' ? 'Thuần chay' : 'Chay có trứng/sữa/mật ong'}</p>
        <h3>{item.product_name}</h3>
        <p className="pack">{item.pack_size}</p>
        {item.may_contain.length > 0 && <p className="warn">Có thể chứa: {item.may_contain.join(', ')}</p>}
        <p className="price">{vnd(item.current_price)}</p>
      </Link>
      <div className="pcard-add">
        <AddControl productId={item.product_id} />
      </div>
    </article>
  )
}
