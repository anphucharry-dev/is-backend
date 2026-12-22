import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { usePrefs } from '../auth/Prefs'
import { fold } from '../lib/format'
import { api } from './client'
import type { AddressOut, AvoidItemOut, BuyerOut, CartOut, CatalogDetail, CatalogPage, CategoryOut, ReviewPage } from './types'

const day = 24 * 60 * 60 * 1000

export const useCategories = () => useQuery({ queryKey: ['categories'], queryFn: () => api<CategoryOut[]>('/categories'), staleTime: day })
/** Shared by useAvoidItems and the diet menu, which may need the list before any component has loaded it. */
export const avoidItemsQuery = { queryKey: ['avoid-items'], queryFn: () => api<AvoidItemOut[]>('/avoid-items'), staleTime: day }
export const useAvoidItems = () => useQuery(avoidItemsQuery)

export type SearchParams = { q?: string; category_id?: number; sort?: string; page?: number; page_size?: number }

/** Product search with the shopper's Thuần chay / avoid choices always applied. */
export function useProducts(params: SearchParams) {
  const { diet, avoid } = usePrefs()
  return useQuery({
    queryKey: ['products', params, diet, avoid],
    queryFn: () => api<CatalogPage>('/products/search', { query: { ...params, diet, avoid } }),
    placeholderData: keepPreviousData,
  })
}

export const useProduct = (id: number) => useQuery({ queryKey: ['product', id], queryFn: () => api<CatalogDetail>(`/products/${id}`) })

export const useReviews = (id: number, page: number) =>
  useQuery({ queryKey: ['reviews', id, page], queryFn: () => api<ReviewPage>(`/products/${id}/reviews`, { query: { page, page_size: 5 } }), placeholderData: keepPreviousData })

/** Avoid-item ids for names such as "Hành", found whatever the accents or case. */
export function useAvoidIds(names: string[]): number[] | undefined {
  const items = useAvoidItems()
  if (!items.data) return undefined
  const wanted = names.map(fold)
  return items.data.filter((i) => wanted.includes(fold(i.item_name))).map((i) => i.avoid_item_id)
}

export function useMe() {
  const { buyerToken } = useAuth()
  return useQuery({ queryKey: ['me', buyerToken], queryFn: () => api<BuyerOut>('/buyers/me', { token: buyerToken }), enabled: !!buyerToken })
}

export function useCart() {
  const { buyerToken } = useAuth()
  return useQuery({ queryKey: ['cart', buyerToken], queryFn: () => api<CartOut>('/buyers/me/cart', { token: buyerToken }), enabled: !!buyerToken })
}

export function useAddresses() {
  const { buyerToken } = useAuth()
  return useQuery({ queryKey: ['addresses', buyerToken], queryFn: () => api<AddressOut[]>('/buyers/me/addresses', { token: buyerToken }), enabled: !!buyerToken })
}
