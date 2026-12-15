import { useState } from 'react'
import { useAvoidItems } from '../api/hooks'
import { Field } from '../components/Field'
import { avoidState } from '../lib/labels'

export type VersionValues = {
  product_name: string; brand: string; manufacturer: string; origin: string; barcode: string; pack_size: string
  ingredients_text: string; warnings_text: string; storage_instructions: string; diet_type: 'VEGAN' | 'VEGETARIAN'
  avoid_statuses: { avoid_item_id: number; status: string }[]
}
export const blankVersion: VersionValues = {
  product_name: '', brand: '', manufacturer: '', origin: '', barcode: '', pack_size: '', ingredients_text: '', warnings_text: '',
  storage_instructions: '', diet_type: 'VEGETARIAN', avoid_statuses: [],
}
const STATES = ['PRESENT', 'MAY_CONTAIN', 'ABSENT', 'UNKNOWN']

/** The declaration of one product version: label facts and, for every avoid item, whether the product has it. */
export function VersionForm({ initial, submitLabel, pending, error, onSubmit }: { initial: VersionValues; submitLabel: string; pending: boolean; error?: string; onSubmit: (v: VersionValues) => void }) {
  const items = useAvoidItems()
  const [v, setV] = useState(initial)
  const set = (k: keyof VersionValues) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }))
  const stateOf = (id: number) => v.avoid_statuses.find((a) => a.avoid_item_id === id)?.status ?? 'UNKNOWN'
  const setState = (id: number, status: string) =>
    setV((s) => ({ ...s, avoid_statuses: [...s.avoid_statuses.filter((a) => a.avoid_item_id !== id), { avoid_item_id: id, status }] }))
  return (
    <form
      className="form"
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit({ ...v, avoid_statuses: (items.data ?? []).map((i) => ({ avoid_item_id: i.avoid_item_id, status: stateOf(i.avoid_item_id) })) })
      }}
    >
      <Field label="Tên sản phẩm" htmlFor="vf-name"><input id="vf-name" value={v.product_name} onChange={set('product_name')} required maxLength={150} /></Field>
      <Field label="Thương hiệu" htmlFor="vf-brand"><input id="vf-brand" value={v.brand} onChange={set('brand')} maxLength={100} /></Field>
      <Field label="Nhà sản xuất" htmlFor="vf-man"><input id="vf-man" value={v.manufacturer} onChange={set('manufacturer')} required maxLength={150} /></Field>
      <Field label="Xuất xứ" htmlFor="vf-origin"><input id="vf-origin" value={v.origin} onChange={set('origin')} required maxLength={100} /></Field>
      <Field label="Quy cách đóng gói" htmlFor="vf-pack" hint="Ví dụ: Chai 250 ml"><input id="vf-pack" value={v.pack_size} onChange={set('pack_size')} required maxLength={100} /></Field>
      <Field label="Mã vạch (EAN)" htmlFor="vf-bar"><input id="vf-bar" value={v.barcode} onChange={set('barcode')} inputMode="numeric" maxLength={14} /></Field>
      <Field label="Loại chay" htmlFor="vf-diet">
        <select id="vf-diet" value={v.diet_type} onChange={set('diet_type')}>
          <option value="VEGETARIAN">Chay</option>
          <option value="VEGAN">Thuần chay (Vegan)</option>
        </select>
      </Field>
      <Field label="Thành phần" htmlFor="vf-ing" hint="Chép đúng như trên nhãn."><textarea id="vf-ing" value={v.ingredients_text} onChange={set('ingredients_text')} required rows={4} /></Field>
      <Field label="Cảnh báo (nếu có)" htmlFor="vf-warn"><textarea id="vf-warn" value={v.warnings_text} onChange={set('warnings_text')} rows={2} /></Field>
      <Field label="Hướng dẫn bảo quản" htmlFor="vf-store"><textarea id="vf-store" value={v.storage_instructions} onChange={set('storage_instructions')} required rows={2} /></Field>
      <fieldset className="panel">
        <legend>Khai báo thành phần cần tránh</legend>
        <p className="muted">Với mỗi mục, chọn sản phẩm có hay không. Chọn “Chưa rõ” nếu bạn chưa xác định được.</p>
        <div className="avoid-grid">
          {(items.data ?? []).map((i) => (
            <div key={i.avoid_item_id} className="field">
              <label htmlFor={`av-${i.avoid_item_id}`}>{i.item_name}</label>
              <select id={`av-${i.avoid_item_id}`} value={stateOf(i.avoid_item_id)} onChange={(e) => setState(i.avoid_item_id, e.target.value)}>
                {STATES.map((s) => (<option key={s} value={s}>{avoidState(s)}</option>))}
              </select>
            </div>
          ))}
        </div>
      </fieldset>
      {error && <p className="err" role="alert">{error}</p>}
      <button type="submit" className="btn btn-primary" disabled={pending}>{pending ? 'Đang lưu…' : submitLabel}</button>
    </form>
  )
}
