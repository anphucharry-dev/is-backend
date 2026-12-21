import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { api, API_URL } from './client'
import type { ComplaintOut, OrderOut, RefundOut } from './types'

type Options = Parameters<typeof api>[1]

/** `api()` bound to the signed-in buyer's token. */
export function useBuyerApi() {
  const { buyerToken } = useAuth()
  return useCallback(<T,>(path: string, options: Options = {}) => api<T>(path, { ...options, token: buyerToken }), [buyerToken])
}

export function useBuyerQuery<T>(key: unknown[], path: string, enabled = true) {
  const { buyerToken } = useAuth()
  return useQuery({ queryKey: [...key, buyerToken], queryFn: () => api<T>(path, { token: buyerToken }), enabled: !!buyerToken && enabled })
}

export const useOrders = () => useBuyerQuery<OrderOut[]>(['orders'], '/buyers/me/orders')
export const useOrder = (id: number) => useBuyerQuery<OrderOut>(['order', id], `/buyers/me/orders/${id}`)
export const useComplaints = () => useBuyerQuery<ComplaintOut[]>(['complaints'], '/buyers/me/complaints')
export const useComplaint = (id: number) => useBuyerQuery<ComplaintOut>(['complaint', id], `/buyers/me/complaints/${id}`)
export const useRefunds = () => useBuyerQuery<RefundOut[]>(['refunds'], '/buyers/me/refunds')

/** Complaint evidence needs the Authorization header, so it is fetched and opened as a blob. */
export async function openEvidence(evidenceId: number, token: string | null) {
  const response = await fetch(`${API_URL}/complaint-evidence/${evidenceId}/file`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) throw new Error('evidence')
  const url = URL.createObjectURL(await response.blob())
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
