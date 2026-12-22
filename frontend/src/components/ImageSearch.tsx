import { X } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { api, messageOf } from '../api/client'
import type { ImageSearchOut } from '../api/types'
import { usePrefs } from '../auth/Prefs'
import { ProductCard } from './ProductCard'

/** Opens the photo-search dialog from anywhere under Layout. */
export const ImageSearchCtx = createContext<() => void>(() => {})
export const useImageSearch = () => useContext(ImageSearchCtx)

const TAGS = { BARCODE: 'Khớp mã vạch', TEXT: 'Khớp chữ trên bao bì', VISION: 'Nhận diện từ ảnh' } as const

/** FR-018: take or upload a photo of a pack; the backend reads its barcode, then its printed words. */
export function ImageSearchDialog({ onClose }: { onClose: () => void }) {
  const { diet, avoid } = usePrefs()
  const [preview, setPreview] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  const search = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('photo', file)
      return api<ImageSearchOut>('/search/by-image', { method: 'POST', form, query: { diet, avoid } })
    },
  })

  function pick(file: File | undefined) {
    if (!file) return
    setPreview(URL.createObjectURL(file))
    search.mutate(file)
  }

  return (
    <dialog ref={dialog} className="dialog" onClose={onClose} aria-labelledby="img-title">
      <div className="dialog-head">
        <h2 id="img-title">Tìm bằng ảnh</h2>
        <button type="button" className="icon-btn" aria-label="Đóng" onClick={() => dialog.current?.close()}>
          <X size={20} aria-hidden />
        </button>
      </div>
      <p className="muted">Chụp mặt trước bao bì có mã vạch hoặc tên sản phẩm. Kết quả theo chế độ ăn và nguyên liệu bạn đang chọn.</p>
      <input ref={input} type="file" accept="image/*" capture="environment" hidden onChange={(e) => pick(e.target.files?.[0])} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-primary" onClick={() => input.current?.click()} disabled={search.isPending}>
          {preview ? 'Chọn ảnh khác' : 'Chụp hoặc chọn ảnh'}
        </button>
      </div>
      {preview && <img className="preview" src={preview} alt="Ảnh bạn vừa chọn" />}
      {search.isPending && (
        <div className="state" role="status">
          <span className="spinner" aria-hidden />
          Đang đọc ảnh…
        </div>
      )}
      {search.isError && (
        <div className="state state-error" role="alert">
          {messageOf(search.error)}
        </div>
      )}
      {search.data && search.data.items.length === 0 && (
        <div className="state" role="status">
          <strong>{search.data.message ?? 'Không tìm thấy'}</strong>
          <span className="muted">Thử chụp gần hơn, đủ sáng, hoặc tìm bằng tên sản phẩm.</span>
        </div>
      )}
      {search.data && search.data.items.length > 0 && (
        <div className="grid grid-dialog" onClick={() => dialog.current?.close()}>
          {search.data.items.map((item) => (
            <ProductCard key={item.product_id} item={item} tag={search.data.matched_by ? TAGS[search.data.matched_by] : undefined} />
          ))}
        </div>
      )}
    </dialog>
  )
}
