import { useContext, useEffect, useState, type ReactNode } from 'react'
import { extractValidationErrors, messageOf } from '../api/client'
import { useAvoidItems } from '../api/hooks'
import type { LabelScanOut } from '../api/types'
import { Field } from '../components/Field'
import { FieldIssues } from '../components/FieldIssues'
import { fieldAnchor, issuesId } from '../lib/fieldIssues'
import { IssueContext } from '../lib/issueContext'
import { avoidState } from '../lib/labels'
import { applyScan, avoidKey, takeScanned, type Conflict } from '../lib/labelScan'
import { LabelScan, noPhotos, type ScanPhotos } from './LabelScan'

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

/** The declaration of one product version: label facts and, for every avoid item, whether the product has it.
 *  The label scan fills the empty fields with suggestions; the scanned photos are handed over with the saved values.
 *  `onValues` hears every change, so the page can check values that are not saved yet. In a saved version a mandatory
 *  item without a status stays "Chưa khai báo" until the seller chooses one; a new product starts with "Chưa rõ". */
export function VersionForm({ initial, submitLabel, pending, error, before, after, saved = false, onValues, onSubmit }: { initial: VersionValues; submitLabel: string; pending: boolean; error?: unknown; before?: ReactNode; after?: ReactNode; saved?: boolean; onValues?: (v: VersionValues) => void; onSubmit: (v: VersionValues, photos: ScanPhotos) => void }) {
  const items = useAvoidItems()
  const [v, setV] = useState(initial)
  const [touched, setTouched] = useState<ReadonlySet<string>>(new Set())
  const [suggested, setSuggested] = useState<ReadonlySet<string>>(new Set())
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [summary, setSummary] = useState<{ filled: number; unread: string[]; notes: string[] } | null>(null)
  const [photos, setPhotos] = useState<ScanPhotos>(noPhotos)
  const issueState = useContext(IssueContext)
  useEffect(() => onValues?.(v), [v, onValues])
  const own = (key: string) => {
    setTouched((s) => new Set(s).add(key))
    setSuggested((s) => { const n = new Set(s); n.delete(key); return n })
    setConflicts((c) => c.filter((x) => x.key !== key))
  }
  const set = (k: keyof VersionValues) => (e: { target: { value: string } }) => { own(k); setV((s) => ({ ...s, [k]: e.target.value })) }
  const stateOf = (item: { avoid_item_id: number; is_mandatory: boolean }) =>
    v.avoid_statuses.find((a) => a.avoid_item_id === item.avoid_item_id)?.status ?? (saved && item.is_mandatory ? '' : 'UNKNOWN')
  const setState = (id: number, status: string) => {
    own(avoidKey(id))
    setV((s) => ({ ...s, avoid_statuses: [...s.avoid_statuses.filter((a) => a.avoid_item_id !== id), { avoid_item_id: id, status }] }))
  }
  // The seller clicked "Dùng gợi ý": the only way a suggested value gets into the form.
  const onUse = (field: string, value: string) => {
    if (field.startsWith('avoid:')) return setState(Number(field.slice(6)), value)
    own(field)
    setV((s) => ({ ...s, [field]: value }))
  }
  function onScan(scan: LabelScanOut, taken: ScanPhotos) {
    const r = applyScan(v, touched, scan)
    setV(r.values)
    setSuggested((s) => new Set([...s, ...r.suggested]))
    setConflicts(r.conflicts)
    setSummary({ filled: r.suggested.length, unread: r.unread, notes: scan.notes })
    setPhotos(taken)
  }
  function onResolve(c: Conflict, take: boolean) {
    own(c.key)
    if (take) setV((s) => takeScanned(s, c))
  }
  // A refused save names the field; a message about something outside this form is listed under it.
  const { fieldErrors, unmappedMessages } = extractValidationErrors(error, { knownFields: Object.keys(blankVersion) })
  const hintOf = (key: string, usual?: string) => (suggested.has(key) ? 'Gợi ý từ nhãn, hãy kiểm tra.' : usual)
  const mark = (key: string) => (suggested.has(key) ? 'suggested' : undefined)
  return (
    <IssueContext.Provider value={{ ...issueState, onUse }}>
    <LabelScan onScan={onScan} conflicts={conflicts} onResolve={onResolve} summary={summary} />
    <form
      className="form"
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit({ ...v, avoid_statuses: (items.data ?? []).map((i) => ({ avoid_item_id: i.avoid_item_id, status: stateOf(i) })).filter((a) => a.status) }, photos)
      }}
    >
      {before}
      <Field label="Tên sản phẩm" name="product_name" htmlFor="vf-name" hint={hintOf('product_name')} error={fieldErrors.product_name}><input id="vf-name" className={mark('product_name')} value={v.product_name} onChange={set('product_name')} required maxLength={150} /></Field>
      <Field label="Thương hiệu" name="brand" htmlFor="vf-brand" hint={hintOf('brand')} error={fieldErrors.brand}><input id="vf-brand" className={mark('brand')} value={v.brand} onChange={set('brand')} maxLength={100} /></Field>
      <Field label="Nhà sản xuất" name="manufacturer" htmlFor="vf-man" hint={hintOf('manufacturer')} error={fieldErrors.manufacturer}><input id="vf-man" className={mark('manufacturer')} value={v.manufacturer} onChange={set('manufacturer')} required maxLength={150} /></Field>
      <Field label="Xuất xứ" name="origin" htmlFor="vf-origin" hint={hintOf('origin')} error={fieldErrors.origin}><input id="vf-origin" className={mark('origin')} value={v.origin} onChange={set('origin')} required maxLength={100} /></Field>
      <Field label="Quy cách đóng gói" name="pack_size" htmlFor="vf-pack" hint={hintOf('pack_size', 'Ví dụ: Chai 250 ml')} error={fieldErrors.pack_size}><input id="vf-pack" className={mark('pack_size')} value={v.pack_size} onChange={set('pack_size')} required maxLength={50} /></Field>
      <Field label="Mã vạch (EAN)" name="barcode" htmlFor="vf-bar" hint={hintOf('barcode')} error={fieldErrors.barcode}><input id="vf-bar" className={mark('barcode')} value={v.barcode} onChange={set('barcode')} inputMode="numeric" maxLength={14} /></Field>
      <Field label="Loại chay" name="diet_type" htmlFor="vf-diet" hint={hintOf('diet_type')} error={fieldErrors.diet_type}>
        <select id="vf-diet" className={mark('diet_type')} value={v.diet_type} onChange={set('diet_type')}>
          <option value="VEGETARIAN">Chay</option>
          <option value="VEGAN">Thuần chay (Vegan)</option>
        </select>
      </Field>
      <Field label="Thành phần" name="ingredients_text" htmlFor="vf-ing" hint={hintOf('ingredients_text', 'Chép đúng như trên nhãn.')} error={fieldErrors.ingredients_text}><textarea id="vf-ing" className={mark('ingredients_text')} value={v.ingredients_text} onChange={set('ingredients_text')} required rows={4} /></Field>
      <Field label="Cảnh báo (nếu có)" name="warnings_text" htmlFor="vf-warn" hint={hintOf('warnings_text')} error={fieldErrors.warnings_text}><textarea id="vf-warn" className={mark('warnings_text')} value={v.warnings_text} onChange={set('warnings_text')} maxLength={500} rows={2} /></Field>
      <Field label="Hướng dẫn bảo quản" name="storage_instructions" htmlFor="vf-store" hint={hintOf('storage_instructions')} error={fieldErrors.storage_instructions}><textarea id="vf-store" className={mark('storage_instructions')} value={v.storage_instructions} onChange={set('storage_instructions')} required maxLength={255} rows={2} /></Field>
      <fieldset className="panel">
        <legend>Khai báo thành phần cần tránh</legend>
        <p className="muted">Với mỗi mục, chọn sản phẩm có hay không. Chọn “Chưa rõ” nếu bạn chưa xác định được.</p>
        <div className="avoid-grid">
          {(items.data ?? []).map((i) => (
            <div key={i.avoid_item_id} className="field" id={fieldAnchor(`avoid:${i.avoid_item_id}`)} tabIndex={-1}>
              <label htmlFor={`av-${i.avoid_item_id}`}>{i.item_name}</label>
              <select id={`av-${i.avoid_item_id}`} className={mark(avoidKey(i.avoid_item_id))} value={stateOf(i)} onChange={(e) => setState(i.avoid_item_id, e.target.value)}
                aria-describedby={issueState.issues.some((x) => x.field === `avoid:${i.avoid_item_id}`) || issueState.notes.some((x) => x.field === `avoid:${i.avoid_item_id}`) ? issuesId(`avoid:${i.avoid_item_id}`) : undefined}>
                {stateOf(i) === '' && <option value="" disabled>Chưa khai báo</option>}
                {STATES.map((s) => (<option key={s} value={s}>{avoidState(s)}</option>))}
              </select>
              {suggested.has(avoidKey(i.avoid_item_id)) && <small className="muted">Gợi ý từ nhãn, hãy kiểm tra.</small>}
              <FieldIssues field={`avoid:${i.avoid_item_id}`} />
            </div>
          ))}
        </div>
      </fieldset>
      {!!error && (
        <div className="err" role="alert">
          <p>{Object.keys(fieldErrors).length > 0 ? 'Chưa lưu được. Hãy sửa các ô được đánh dấu.' : messageOf(error)}</p>
          {unmappedMessages.map((m) => <p key={m}>{m}</p>)}
        </div>
      )}
      {after}
      <button type="submit" className="btn btn-primary" disabled={pending}>{pending ? 'Đang lưu…' : submitLabel}</button>
    </form>
    </IssueContext.Provider>
  )
}
