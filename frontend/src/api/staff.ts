import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { API_URL, api } from './client'
import type { ApplicationDetailOut, ApplicationQueueItem, ReviewDetailOut, ReviewQueueItem, StaffMeOut } from './types'

type Options = Parameters<typeof api>[1]

/** `api()` bound to the staff token. */
export function useStaffApi() {
  const { staffToken } = useAuth()
  return useCallback(<T,>(path: string, options: Options = {}) => api<T>(path, { ...options, token: staffToken }), [staffToken])
}

export function useStaffQuery<T>(key: unknown[], path: string, query?: Record<string, string>) {
  const { staffToken } = useAuth()
  return useQuery({ queryKey: ['staff', ...key, staffToken], queryFn: () => api<T>(path, { token: staffToken, query }), enabled: !!staffToken })
}

export const useStaffMe = () => useStaffQuery<StaffMeOut>(['me'], '/staff/me')
export const useApplicationQueue = (status: string) => useStaffQuery<ApplicationQueueItem[]>(['applications', status], '/staff/seller-applications', { status })
export const useApplication = (id: number) => useStaffQuery<ApplicationDetailOut>(['application', id], `/staff/seller-applications/${id}`)
export const useVersionQueue = (status: string) => useStaffQuery<ReviewQueueItem[]>(['versions', status], '/staff/product-versions', { status })
export const useVersion = (id: number) => useStaffQuery<ReviewDetailOut>(['version', id], `/staff/product-versions/${id}`)

/** Private files need the Authorization header, so they are fetched and opened as a blob. */
export async function openFile(path: string, token: string | null) {
  const response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) throw new Error('file')
  const url = URL.createObjectURL(await response.blob())
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

/** Label image as an object URL for an <img>, fetched with the staff token. */
export async function fetchImage(path: string, token: string | null): Promise<string> {
  const response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) throw new Error('image')
  return URL.createObjectURL(await response.blob())
}
