import { X } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, messageOf } from '../api/client'
import type { ImageSearchOut } from '../api/types'
import { usePrefs } from '../auth/Prefs'
import { vnd } from '../lib/format'
import { CAMERA_CONSTRAINTS, candidatesOf } from '../lib/imageSearchView'
import { ProductCard, ProductImage } from './ProductCard'

/** Opens the photo-search dialog from anywhere under Layout. */
export const ImageSearchCtx = createContext<() => void>(() => {})
export const useImageSearch = () => useContext(ImageSearchCtx)

const TAGS = { BARCODE: 'Khớp mã vạch', VISUAL: 'Giống ảnh sản phẩm', TEXT: 'Khớp chữ trên bao bì', VISION: 'Nhận diện từ ảnh' } as const

/** A Vietnamese reason for a getUserMedia failure (DOMException name). */
function cameraError(e: unknown): string {
  const name = e instanceof DOMException ? e.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'Bạn chưa cho phép dùng camera. Hãy bật quyền camera cho trang này trong cài đặt trình duyệt rồi thử lại, hoặc chọn ảnh có sẵn.'
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'Không tìm thấy camera trên thiết bị này. Hãy chọn ảnh có sẵn.'
  if (name === 'NotReadableError') return 'Camera đang được ứng dụng khác sử dụng. Hãy đóng ứng dụng đó rồi thử lại.'
  return 'Không mở được camera. Hãy thử lại hoặc chọn ảnh có sẵn.'
}

/** FR-018: take or upload a photo of a pack. The backend reads its barcode, else compares its look with the approved
 *  product photos and re-ranks the closest ones with the words it reads; look-alike results are offered as up to three
 *  candidates ("Có phải sản phẩm này?") instead of jumping to one product. */
export function ImageSearchDialog({ onClose }: { onClose: () => void }) {
  const { diet, avoid } = usePrefs()
  const [preview, setPreview] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const stream = useRef<MediaStream | null>(null)
  const closed = useRef(false)
  const [camera, setCamera] = useState<'off' | 'starting' | 'on'>('off')
  const [cameraMsg, setCameraMsg] = useState<string | null>(null)
  const [fromCamera, setFromCamera] = useState(false)

  function stopCamera() {
    stream.current?.getTracks().forEach((t) => t.stop())
    stream.current = null
    if (video.current) video.current.srcObject = null
    setCamera('off')
  }

  useEffect(() => {
    closed.current = false
    dialog.current?.showModal()
    // Unmount (dialog removed by the parent): never leave the camera light on.
    return () => {
      closed.current = true
      stream.current?.getTracks().forEach((t) => t.stop())
      stream.current = null
    }
  }, [])
  useEffect(() => {
    if (camera === 'on' && video.current && stream.current) {
      video.current.srcObject = stream.current
      video.current.play().catch(() => {})
    }
  }, [camera])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  const search = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('photo', file)
      return api<ImageSearchOut>('/search/by-image', { method: 'POST', form, query: { diet, avoid } })
    },
  })

  async function startCamera() {
    setCameraMsg(null)
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraMsg('Trình duyệt này không hỗ trợ webcam (cần HTTPS hoặc localhost). Hãy chọn ảnh có sẵn.')
      return
    }
    setCamera('starting')
    try {
      const s = await navigator.mediaDevices.getUserMedia(CAMERA_CONSTRAINTS)
      if (closed.current) {
        s.getTracks().forEach((t) => t.stop()) // the dialog closed while the browser was asking
        return
      }
      stream.current = s
      setCamera('on')
    } catch (e) {
      setCamera('off')
      setCameraMsg(cameraError(e))
    }
  }

  function capture() {
    const v = video.current
    if (!v || !v.videoWidth) return
    const canvas = document.createElement('canvas')
    canvas.width = v.videoWidth
    canvas.height = v.videoHeight
    canvas.getContext('2d')?.drawImage(v, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setCameraMsg('Không chụp được ảnh từ camera. Hãy thử lại.')
          return
        }
        stopCamera()
        pick(new File([blob], 'webcam.jpg', { type: 'image/jpeg' }), true)
      },
      'image/jpeg',
      0.9,
    )
  }

  function close() {
    closed.current = true
    stopCamera()
    onClose()
  }

  function pick(file: File | undefined, camera = false) {
    if (!file) return
    setFromCamera(camera)
    setPreview(URL.createObjectURL(file))
    search.mutate(file)
  }

  function retake() {
    search.reset()
    setPreview(null)
    startCamera()
  }

  const candidates = candidatesOf(search.data)

  return (
    <dialog ref={dialog} className="dialog" onClose={close} aria-labelledby="img-title">
      <div className="dialog-head">
        <h2 id="img-title">Tìm bằng ảnh</h2>
        <button type="button" className="icon-btn" aria-label="Đóng" onClick={() => dialog.current?.close()}>
          <X size={20} aria-hidden />
        </button>
      </div>
      <p className="muted">Chụp mặt trước bao bì có mã vạch hoặc tên sản phẩm. Kết quả theo chế độ ăn và nguyên liệu bạn đang chọn.</p>
      <input ref={input} type="file" accept="image/*" capture="environment" hidden onChange={(e) => pick(e.target.files?.[0])} />
      <div className="dialog-actions">
        <button type="button" className="btn btn-primary" onClick={() => { stopCamera(); input.current?.click() }} disabled={search.isPending}>
          {preview ? 'Chọn ảnh khác' : 'Chụp hoặc chọn ảnh'}
        </button>
        {camera === 'off' ? (
          <button type="button" className="btn btn-ghost" onClick={preview && fromCamera ? retake : startCamera} disabled={search.isPending}>
            {preview && fromCamera ? 'Chụp lại' : 'Dùng webcam'}
          </button>
        ) : (
          <button type="button" className="btn btn-ghost" onClick={stopCamera}>
            Tắt webcam
          </button>
        )}
      </div>
      {cameraMsg && (
        <div className="state state-error" role="alert">
          {cameraMsg}
        </div>
      )}
      {camera === 'starting' && (
        <div className="state" role="status">
          <span className="spinner" aria-hidden />
          Đang mở camera…
        </div>
      )}
      {camera === 'on' && (
        <div className="webcam">
          <video ref={video} className="webcam-video" autoPlay playsInline muted aria-label="Hình xem trước từ webcam" />
          <button type="button" className="btn btn-primary" onClick={capture} disabled={search.isPending}>
            Chụp
          </button>
        </div>
      )}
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
      {candidates.length > 0 && (
        <section className="candidates" aria-labelledby="cand-title">
          <h3 id="cand-title">Có phải sản phẩm này?</h3>
          <p className="muted">Các sản phẩm trông giống ảnh của bạn nhất. Không đúng? Bấm “{fromCamera ? 'Chụp lại' : 'Chọn ảnh khác'}” và chụp rõ nhãn hơn.</p>
          <ol className="candidate-list">
            {candidates.map(({ item, percent }) => (
              <li key={item.product_id}>
                <Link to={`/san-pham/${item.product_id}`} className="candidate" onClick={() => dialog.current?.close()}>
                  <ProductImage item={item} />
                  <span className="candidate-text">
                    <b>{item.product_name}</b>
                    <span className="muted">{item.shop.shop_name} · {item.pack_size}</span>
                    <span className="price">{vnd(item.current_price)}</span>
                  </span>
                  {percent !== null && <span className="candidate-score" title="Độ giống với ảnh bạn chụp">{percent}%</span>}
                </Link>
              </li>
            ))}
          </ol>
        </section>
      )}
      {search.data && search.data.items.length > 0 && candidates.length === 0 && (
        <div className="grid grid-dialog" onClick={() => dialog.current?.close()}>
          {search.data.items.map((item) => (
            <ProductCard key={item.product_id} item={item} tag={search.data.matched_by ? TAGS[search.data.matched_by] : undefined} />
          ))}
        </div>
      )}
    </dialog>
  )
}
