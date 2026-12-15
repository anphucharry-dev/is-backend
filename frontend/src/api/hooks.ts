import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { usePrefs } from '../auth/Prefs'
import { api } from './client'
import type { AddressOut, AvoidItemOut, BuyerOut, CartOut, CatalogDetail, CatalogPage, CategoryOut, ReviewPage } from './types'

const day = 24 * 60 * 60 * 1000

export const useCategories = () => useQuery({ queryKey: ['categories'], queryFn: () => api<CategoryOut[]>('/categories'), staleTime: day })
export const useAvoidItems = () => useQuery({ queryKey: ['avoid-items'], queryFn: () => api<AvoidItemOut[]>('/avoid-items'), staleTime: day })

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
