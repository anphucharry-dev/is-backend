import { useQuery } from '@tanstack/react-query'
import { ImageOff } from 'lucide-react'
import { useState } from 'react'
import { imageUrl } from '../api/client'
import { fetchImage } from '../api/staff'
import { useAuth } from '../auth/AuthContext'

/** Small photo of a product on sale; a plain sign when there is none to show. The name stands next to it. */
export function ProductPhoto({ imageId }: { imageId: number | null }) {
  const [broken, setBroken] = useState<number | null>(null)
  return (
    <span className="thumb">
      {imageId && broken !== imageId ? <img src={imageUrl(imageId)} alt="" width={64} height={64} loading="lazy" onError={() => setBroken(imageId)} /> : <ImageOff size={22} aria-hidden />}
    </span>
  )
}

/** The photo of the product a measure is about. It is private while the product is hidden, so it is fetched with the token. */
export function MeasurePhoto({ id }: { id: number }) {
  const { staffToken } = useAuth()
  const photo = useQuery({ queryKey: ['staff', 'measure-photo', id, staffToken], queryFn: () => fetchImage(`/staff/measures/${id}/photo`, staffToken), staleTime: Infinity, gcTime: Infinity, retry: false })
  return <span className="thumb">{photo.data ? <img src={photo.data} alt="" width={64} height={64} /> : <ImageOff size={22} aria-hidden />}</span>
}
