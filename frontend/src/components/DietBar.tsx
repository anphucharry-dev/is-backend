import { useAvoidItems } from '../api/hooks'
import type { Diet } from '../api/types'
import { usePrefs } from '../auth/Prefs'

const MODES: { value: Diet; label: string; hint: string }[] = [
  { value: '', label: 'Tất cả', hint: 'Mọi sản phẩm đang bán' },
  { value: 'NON_VEGAN', label: 'Chay', hint: 'Gồm cả chay có trứng, sữa, mật ong' },
  { value: 'VEGAN', label: 'Thuần chay', hint: 'Không có nguyên liệu động vật' },
]

/** The dietary mode and the ingredients to avoid, always visible: every list and search obeys them. */
export function DietBar() {
  const { diet, setDiet, avoid, toggleAvoid, clearAvoid } = usePrefs()
  const items = useAvoidItems()
  return (
    <div className="dietbar">
      <div className="dietbar-in">
        <div className="seg" role="radiogroup" aria-label="Chế độ ăn">
          {MODES.map((m) => (
            <button key={m.label} type="button" role="radio" aria-checked={diet === m.value} title={m.hint} className={diet === m.value ? 'on' : ''} onClick={() => setDiet(m.value)}>
              {m.label}
            </button>
          ))}
        </div>
        <details className="avoid">
          <summary>
            Tránh nguyên liệu{avoid.length > 0 && <span className="count">{avoid.length}</span>}
          </summary>
          <div className="avoid-pop">
            <p className="muted">Chỉ hiện sản phẩm khai rõ là không có. Sản phẩm chưa khai hoặc chưa rõ sẽ bị ẩn.</p>
            {items.isLoading && <span className="muted">Đang tải…</span>}
            <div className="chips">
              {items.data?.map((i) => (
                <label key={i.avoid_item_id} className={`chip-toggle ${avoid.includes(i.avoid_item_id) ? 'on' : ''}`}>
                  <input type="checkbox" checked={avoid.includes(i.avoid_item_id)} onChange={() => toggleAvoid(i.avoid_item_id)} />
                  {i.item_name}
                </label>
              ))}
            </div>
            {avoid.length > 0 && (
              <button type="button" className="btn btn-ghost" onClick={clearAvoid}>
                Bỏ chọn tất cả
              </button>
            )}
          </div>
        </details>
        {diet === 'VEGAN' && <span className="dietnote">Sản phẩm "có thể chứa" được giữ lại và có cảnh báo.</span>}
      </div>
    </div>
  )
}
