import { useQuery } from '@tanstack/react-query'
import { ImageOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { fetchImage } from '../api/staff'
import { useAuth } from '../auth/AuthContext'

/** Small product photo in the shop's own list. A photo that is not on sale is private, so it is fetched with the shop's
 *  token, and only once the row is near the screen. The box has a fixed size: nothing moves when the photo arrives. */
export function ProductThumb({ imageId }: { imageId: number | null | undefined }) {
  const { sellerToken } = useAuth()
  const box = useRef<HTMLSpanElement>(null)
  const [near, setNear] = useState(false)
  useEffect(() => {
    if (!imageId || !box.current) return
    const seen = new IntersectionObserver((rows) => {
      if (rows.some((r) => r.isIntersecting)) {
        setNear(true)
        seen.disconnect()
      }
    }, { rootMargin: '200px' })
    seen.observe(box.current)
    return () => seen.disconnect()
  }, [imageId])
  const photo = useQuery({
    queryKey: ['seller', 'image', imageId, sellerToken],
    queryFn: () => fetchImage(`/product-images/${imageId}/file`, sellerToken),
    enabled: near && !!imageId,
    staleTime: Infinity,
    gcTime: Infinity,
  })
  // The name of the product stands next to it, so the photo itself is decoration for a screen reader.
  return (
    <span className="thumb" ref={box}>
      {photo.data ? <img src={photo.data} alt="" width={64} height={64} /> : <ImageOff size={22} aria-hidden />}
    </span>
  )
}
