import { useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useSellerApi } from '../api/seller'
import { Field } from '../components/Field'
import { highPriceQuestion, typedPrice, type PriceGuide } from '../lib/price'

/** A price in đồng; the amount being typed is shown as money, so a zero too many is easy to see. */
export function PriceField({ id, label, name, value, onChange, required, placeholder }: { id: string; label: string; name?: string; value: string; onChange: (v: string) => void; required?: boolean; placeholder?: string }) {
  const shown = typedPrice(value)
  return (
    <Field label={label} name={name} htmlFor={id} hint={shown ? `Đang nhập: ${shown}` : undefined}>
      <input id={id} type="number" min={1000} step={500} value={value} onChange={(e) => onChange(e.target.value)} required={required} placeholder={placeholder} />
    </Field>
  )
}

/** Asks once more before an unusually high price is saved. `check` runs `go` at once when there is nothing to ask;
 *  without an answer from the server it does not stand in the way. */
export function useHighPrice(price: string) {
  const call = useSellerApi()
  const queries = useQueryClient()
  const [asked, setAsked] = useState<{ price: string; question: string; go: () => void } | null>(null)
  async function check(categoryId: number, productId: number | null, go: () => void) {
    const guide = await queries.fetchQuery({
      queryKey: ['price-guide', categoryId, productId], staleTime: 60_000, retry: false,
      queryFn: () => call<PriceGuide>('/sellers/me/price-guide', { query: { category_id: categoryId, product_id: productId } }),
    }).catch(() => null)
    const question = highPriceQuestion(Number(price), guide)
    if (question) setAsked({ price, question, go })
    else go()
  }
  // Typing another price takes the question away.
  const question = asked && asked.price === price ? (
    <div className="issue issue-warning price-ask" role="alertdialog" aria-labelledby="price-ask">
      <TriangleAlert aria-hidden size={16} />
      <div>
        <p id="price-ask"><b>{asked.question}</b></p>
        <div className="actions">
          <button type="button" className="btn btn-ghost" autoFocus onClick={() => setAsked(null)}>Sửa lại giá</button>
          <button type="button" className="btn btn-ghost" onClick={() => { setAsked(null); asked.go() }}>Giá đúng, lưu {typedPrice(price)}</button>
        </div>
      </div>
    </div>
  ) : null
  return { check, question }
}
