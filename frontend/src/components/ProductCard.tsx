import { Link } from 'react-router-dom'
import { imageUrl } from '../api/client'
import type { CatalogItem } from '../api/types'
import { DIET_LABEL, vnd } from '../lib/format'

const TILES = ['#DCEFD9', '#FCE9B8', '#F8D7C4', '#D3E6EF', '#E4DAF0', '#F3DADA']

export function DietBadge({ diet }: { diet: string }) {
  return <span className={`badge ${diet === 'VEGAN' ? 'badge-vegan' : 'badge-veg'}`}>{DIET_LABEL[diet] ?? diet}</span>
}

export function ProductImage({ item, size }: { item: Pick<CatalogItem, 'front_image_id' | 'category' | 'product_name'>; size?: 'large' }) {
  const tile = TILES[item.category.category_id % TILES.length]
  if (item.front_image_id) return <img className={`pimg ${size ?? ''}`} src={imageUrl(item.front_image_id)} alt={item.product_name} loading="lazy" />
  return (
    <div className={`pimg tile ${size ?? ''}`} style={{ background: tile }} role="img" aria-label={item.product_name}>
      <span>{item.category.category_name}</span>
    </div>
  )
}

export function ProductCard({ item, tag }: { item: CatalogItem; tag?: string }) {
  return (
    <Link to={`/san-pham/${item.product_id}`} className="card product">
      <div className="pimg-wrap">
        <ProductImage item={item} />
        {tag && <span className="match-tag">{tag}</span>}
      </div>
      <div className="product-body">
        <DietBadge diet={item.diet_type} />
        <h3>{item.product_name}</h3>
        <p className="muted">{[item.brand, item.pack_size].filter(Boolean).join(' · ')}</p>
        {item.may_contain.length > 0 && <p className="warn">Có thể chứa: {item.may_contain.join(', ')}</p>}
        <div className="product-foot">
          <strong className="price">{vnd(item.current_price)}</strong>
          <span className="muted shop">{item.shop.shop_name}</span>
        </div>
      </div>
    </Link>
  )
}
