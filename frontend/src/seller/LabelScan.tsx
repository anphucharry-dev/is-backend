import { useMutation } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { messageOf } from '../api/client'
import { useSellerApi } from '../api/seller'
import type { LabelScanOut } from '../api/types'
import { avoidState } from '../lib/labels'
import type { Conflict } from '../lib/labelScan'
import { Field } from '../components/Field'

/** Photos the seller scanned; they become the label photos of the version when the form is saved. */
export type ScanPhotos = { front: File | null; ingredients: File | null }
export const noPhotos: ScanPhotos = { front: null, ingredients: null }

const shown = (c: Conflict, value: string) => (c.key.startsWith('avoid-') ? avoidState(value) : c.key === 'diet_type' ? (value === 'VEGAN' ? 'Thuần chay' : 'Chay') : value)

/** "Quét nhãn bao bì (OCR)": reads the front and the ingredients side and offers the values to the form. */
export function LabelScan({ onScan, conflicts, onResolve, summary }: {
  onScan: (scan: LabelScanOut, photos: ScanPhotos) => void
  conflicts: Conflict[]
  onResolve: (c: Conflict, take: boolean) => void
  summary: { filled: number; unread: string[]; notes: string[] } | null
}) {
  const call = useSellerApi()
  const front = useRef<HTMLInputElement>(null)
  const back = useRef<HTMLInputElement>(null)
  const [onePhoto, setOnePhoto] = useState(false)
  const [hint, setHint] = useState<string | null>(null)
  const scan = useMutation({
    mutationFn: async (photos: ScanPhotos) => {
      const form = new FormData()
      for (const f of new Set([photos.front, photos.ingredients])) if (f) form.append('files', f)
      return { result: await call<LabelScanOut>('/ocr/label-scan', { method: 'POST', form }), photos }
    },
    onSuccess: ({ result, photos }) => onScan(result, photos),
  })
  function start() {
    const a = front.current?.files?.[0] ?? null
    const b = onePhoto ? a : (back.current?.files?.[0] ?? null)
    if (!a && !b) return setHint('Chọn ít nhất một ảnh nhãn.')
    setHint(null)
    scan.mutate({ front: a, ingredients: b })
  }
  return (
    <section className="panel scan" aria-labelledby="scan-title">
      <h2 id="scan-title">Quét nhãn bao bì (OCR)</h2>
      <p className="muted">Chụp thẳng, đủ sáng. Hệ thống đọc chữ và mã vạch rồi điền gợi ý vào các ô bên dưới; bạn kiểm tra lại từng ô. Ngành hàng và giá bán không có trên nhãn nên bạn tự nhập.</p>
      <div className="scan-inputs">
        <Field label="Ảnh mặt trước" htmlFor="scan-front"><input id="scan-front" ref={front} type="file" accept=".jpg,.jpeg,.png,.webp" /></Field>
        {!onePhoto && <Field label="Ảnh mặt có thành phần" htmlFor="scan-back"><input id="scan-back" ref={back} type="file" accept=".jpg,.jpeg,.png,.webp" /></Field>}
      </div>
      <label className="check"><input type="checkbox" checked={onePhoto} onChange={(e) => setOnePhoto(e.target.checked)} /> Một ảnh có cả mặt trước và thành phần</label>
      <div className="actions">
        <button type="button" className="btn btn-primary" onClick={start} disabled={scan.isPending}>{scan.isPending ? 'Đang đọc nhãn…' : 'Quét nhãn'}</button>
      </div>
      {hint && <p className="err" role="alert">{hint}</p>}
      {scan.isError && <p className="err" role="alert">{messageOf(scan.error)}</p>}
      {summary && !scan.isPending && (
        <div className="scan-result" role="status">
          <p><b>{summary.filled > 0 ? `Đã điền gợi ý cho ${summary.filled} mục.` : 'Không có mục nào được điền thêm.'}</b> Các ô được đánh dấu “Gợi ý từ nhãn” cần bạn kiểm tra trước khi lưu.</p>
          {summary.unread.length > 0 && <p className="flag flag-warn">Chưa đọc được: {summary.unread.join(', ')}. Hãy nhập tay nếu nhãn có ghi.</p>}
          {summary.notes.map((n) => <p key={n} className="muted">{n}</p>)}
          <p className="muted">Khi bạn lưu, ảnh vừa quét được gắn làm ảnh nhãn của sản phẩm.</p>
        </div>
      )}
      {conflicts.length > 0 && (
        <div className="flag flag-warn">
          <b>Nhãn ghi khác với nội dung bạn đã nhập. Chọn giữ lại hay thay thế:</b>
          <ul className="plain">
            {conflicts.map((c) => (
              <li key={c.key} className="scan-conflict">
                <span><b>{c.label}</b>: bạn nhập “{shown(c, c.current)}”, nhãn ghi “{shown(c, c.scanned)}”</span>
                <span className="row-actions">
                  <button type="button" className="btn btn-ghost" onClick={() => onResolve(c, false)}>Giữ của tôi</button>
                  <button type="button" className="btn btn-ghost" onClick={() => onResolve(c, true)}>Dùng theo nhãn</button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
