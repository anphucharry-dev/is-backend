import { Minus, Plus } from 'lucide-react'
import { useCartLine } from '../api/cart'

/** "Thêm" turns into a quantity stepper once the product is in the cart. */
export function AddControl({ productId, max, label = 'Thêm' }: { productId: number; max?: number; label?: string }) {
  const { quantity, set, pending } = useCartLine(productId)
  if (quantity === 0)
    return (
      <button type="button" className="btn btn-primary btn-block" onClick={() => set(1)} disabled={pending}>
        {label}
      </button>
    )
  return (
    <div className="stepper" role="group" aria-label="Số lượng trong giỏ">
      <button type="button" onClick={() => set(quantity - 1)} disabled={pending} aria-label="Giảm">
        <Minus size={18} aria-hidden />
      </button>
      <output aria-live="polite">{quantity}</output>
      <button type="button" onClick={() => set(quantity + 1)} disabled={pending || (max !== undefined && quantity >= max)} aria-label="Tăng">
        <Plus size={18} aria-hidden />
      </button>
    </div>
  )
}
