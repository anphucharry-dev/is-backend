import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { api } from './client'
import type { DocumentTypeOut, SellerBadges, MeasureOut, SellerComplaintOut, SellerMeOut, SellerProductDetail, SellerProductOut, SellerShopOrderOut, VersionOut } from './types'

type Options = Parameters<typeof api>[1]

/** `api()` bound to the seller token. */
export function useSellerApi() {
  const { sellerToken } = useAuth()
  return useCallback(<T,>(path: string, options: Options = {}) => api<T>(path, { ...options, token: sellerToken }), [sellerToken])
}

/** Attach scanned photos as label photos of a version: FRONT and INGREDIENTS, skipping a face that already has one. */
export function useAttachPhotos() {
  const call = useSellerApi()
  return useCallback(async (versionId: number, photos: { front: File | null; ingredients: File | null }, existing: string[] = []) => {
    let added = 0
    for (const [face, file] of [['FRONT', photos.front], ['INGREDIENTS', photos.ingredients]] as const) {
      if (!file || existing.includes(face)) continue
      const form = new FormData()
      form.set('face', face)
      form.set('file', file)
      await call(`/sellers/me/versions/${versionId}/images`, { method: 'POST', form })
      added += 1
    }
    return added
  }, [call])
}

export function useSellerQuery<T>(key: unknown[], path: string, enabled = true, refetchInterval?: number) {
  const { sellerToken } = useAuth()
  return useQuery({ queryKey: ['seller', ...key, sellerToken], queryFn: () => api<T>(path, { token: sellerToken }), enabled: !!sellerToken && enabled, refetchInterval })
}

export const useShop = () => useSellerQuery<SellerMeOut>(['me'], '/sellers/me')
/** Numbers on the tabs: every minute, and after every action (main.tsx). */
export const useShopBadges = () => useSellerQuery<SellerBadges>(['badges'], '/sellers/me/badges', true, 60_000)
export const useShopProducts = () => useSellerQuery<SellerProductOut[]>(['products'], '/sellers/me/products')
export const useShopProduct = (id: number) => useSellerQuery<SellerProductDetail>(['product', id], `/sellers/me/products/${id}`)
export const useShopVersion = (id: number | undefined) => useSellerQuery<VersionOut>(['version', id], `/sellers/me/versions/${id}`, id !== undefined)
export const useShopOrders = () => useSellerQuery<SellerShopOrderOut[]>(['orders'], '/sellers/me/orders')
export const useShopComplaints = () => useSellerQuery<SellerComplaintOut[]>(['complaints'], '/sellers/me/complaints')
export const useShopMeasures = () => useSellerQuery<MeasureOut[]>(['measures'], '/sellers/me/measures')
export const useDocumentTypes = (appliesTo: 'SELLER' | 'PRODUCT') =>
  useQuery({ queryKey: ['document-types', appliesTo], queryFn: () => api<DocumentTypeOut[]>('/document-types', { query: { applies_to: appliesTo } }), staleTime: 3_600_000 })
