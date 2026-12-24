import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { API_URL, api } from './client'
import type { ApplicationDetailOut, ApplicationQueueItem, ReviewDetailOut, ReviewQueueItem, StaffBadges, StaffComplaintItem, StaffComplaintOut, StaffMeOut } from './types'

type Options = Parameters<typeof api>[1]

/** `api()` bound to the staff token. */
export function useStaffApi() {
  const { staffToken } = useAuth()
  return useCallback(<T,>(path: string, options: Options = {}) => api<T>(path, { ...options, token: staffToken }), [staffToken])
}

export function useStaffQuery<T>(key: unknown[], path: string, query?: Record<string, string>, refetchInterval?: number, enabled = true) {
  const { staffToken } = useAuth()
  return useQuery({ queryKey: ['staff', ...key, staffToken], queryFn: () => api<T>(path, { token: staffToken, query }), enabled: enabled && !!staffToken, refetchInterval })
}

export const useStaffMe = () => useStaffQuery<StaffMeOut>(['me'], '/staff/me')
/** Numbers on the tabs: every minute, and after every action (main.tsx). */
export const useStaffBadges = () => useStaffQuery<StaffBadges>(['badges'], '/staff/badges', undefined, 60_000)
export const useApplicationQueue = (status: string) => useStaffQuery<ApplicationQueueItem[]>(['applications', status], '/staff/seller-applications', { status })
/** Read again while the page is open: a paper may expire, another shop may be approved with the same tax code, the shop may send a new round. */
export const useApplication = (id: number) => useStaffQuery<ApplicationDetailOut>(['application', id], `/staff/seller-applications/${id}`, undefined, 30_000)
export const useVersionQueue = (status: string) => useStaffQuery<ReviewQueueItem[]>(['versions', status], '/staff/product-versions', { status })
export const useVersion = (id: number) => useStaffQuery<ReviewDetailOut>(['version', id], `/staff/product-versions/${id}`)
export const useStaffComplaints = (query: Record<string, string>) => useStaffQuery<StaffComplaintItem[]>(['complaints', query], '/staff/complaints', query)
export const useStaffComplaint = (id: number) => useStaffQuery<StaffComplaintOut>(['complaint', id], `/staff/complaints/${id}`, undefined, undefined, Number.isFinite(id))

/** Private files need the Authorization header, so they are fetched and opened as a blob. */
export async function openFile(path: string, token: string | null) {
  const response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) throw new Error('file')
  const url = URL.createObjectURL(await response.blob())
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

/** Label image as an object URL for an <img>, fetched with a staff or seller token. */
export async function fetchImage(path: string, token: string | null): Promise<string> {
  const response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) throw new Error('image')
  return URL.createObjectURL(await response.blob())
}
