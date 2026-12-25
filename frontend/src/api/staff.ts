import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { API_URL, api } from './client'
import type { ApplicationDetailOut, ApplicationQueueItem, AuditPerson, AuditView, CriteriaItem, CriteriaPaper, MeasureBoard, MeasureDetailOut, MeasureTargets, PaymentBoard, RefundBoard, RequiredPaper, ReviewDetailOut, ReviewQueueItem, SellerPage, SellerRightsOut, StaffAccount, StaffBadges, StaffComplaintItem, StaffComplaintOut, StaffMeOut, StaffPermission, StaffRole, WaitingComplaints, WorkQueues } from './types'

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

/** Read again every minute: the administrator may change a right while this person is signed in. */
export const useStaffMe = () => useStaffQuery<StaffMeOut>(['me'], '/staff/me', undefined, 60_000)
/** Numbers on the menu: every minute, and after every action (main.tsx). */
export const useStaffBadges = () => useStaffQuery<StaffBadges>(['badges'], '/staff/badges', undefined, 60_000)
export const useWorkQueues = () => useStaffQuery<WorkQueues>(['work-queues'], '/staff/work-queues', undefined, 60_000)
export const useApplicationQueue = (status: string) => useStaffQuery<ApplicationQueueItem[]>(['applications', status], '/staff/seller-applications', { status })
/** Read again while the page is open: a paper may expire, another shop may be approved with the same tax code, the shop may send a new round. */
export const useApplication = (id: number) => useStaffQuery<ApplicationDetailOut>(['application', id], `/staff/seller-applications/${id}`, undefined, 30_000)
export const useVersionQueue = (status: string) => useStaffQuery<ReviewQueueItem[]>(['versions', status], '/staff/product-versions', { status })
export const useVersion = (id: number) => useStaffQuery<ReviewDetailOut>(['version', id], `/staff/product-versions/${id}`)
export const useStaffComplaints = (query: Record<string, string>) => useStaffQuery<StaffComplaintItem[]>(['complaints', query], '/staff/complaints', query)
export const useStaffComplaint = (id: number) => useStaffQuery<StaffComplaintOut>(['complaint', id], `/staff/complaints/${id}`, undefined, undefined, Number.isFinite(id))
export const useSellerSearch = (query: Record<string, string>) => useStaffQuery<SellerPage>(['sellers', query], '/staff/sellers/search', query)
export const useSellerRights = (id: number) => useStaffQuery<SellerRightsOut>(['seller-rights', id], `/staff/sellers/${id}`, undefined, 30_000, Number.isFinite(id))
export const useMeasureBoard = (tab: string, page: number) => useStaffQuery<MeasureBoard>(['measures', tab, page], '/staff/measures/board', { tab, page: String(page) })
export const useWaitingComplaints = (page: number, enabled: boolean) => useStaffQuery<WaitingComplaints>(['measures', 'waiting', page], '/staff/measures/waiting-complaints', { page: String(page) }, 60_000, enabled)
export const useMeasure = (id: number) => useStaffQuery<MeasureDetailOut>(['measure', id], `/staff/measures/${id}/detail`, undefined, 30_000, Number.isFinite(id))
export const useMeasureTargets = (query: Record<string, string> | null) => useStaffQuery<MeasureTargets>(['measure-targets', query], '/staff/measures/targets', query ?? undefined, undefined, query !== null)
export const useRefundBoard = (tab: string, page: number) => useStaffQuery<RefundBoard>(['refund-board', tab, page], '/staff/refunds/board', { tab, page: String(page) })
/** Read again while the page is open: what an answer will do changes when the 30 minutes to pay run out. */
export const usePaymentBoard = (page: number) => useStaffQuery<PaymentBoard>(['payment-board', page], '/staff/payments/board', { page: String(page) }, 30_000)
export const useStaffRoles = () => useStaffQuery<StaffRole[]>(['roles'], '/staff/roles')
export const useStaffPermissions = () => useStaffQuery<StaffPermission[]>(['permissions'], '/staff/permissions')
export const useStaffAccounts = () => useStaffQuery<StaffAccount[]>(['accounts'], '/staff/accounts')
export const useCriteriaPapers = () => useStaffQuery<CriteriaPaper[]>(['criteria', 'papers'], '/staff/criteria/document-types')
export const useRequiredPapers = (category: number) => useStaffQuery<RequiredPaper[]>(['criteria', 'needs', category], `/staff/criteria/categories/${category}/required-documents`)
export const useCriteriaItems = () => useStaffQuery<CriteriaItem[]>(['criteria', 'items'], '/staff/criteria/avoid-items')
/** `query` null: the dates make no sense, so nothing is asked. */
export const useAuditLog = (query: Record<string, string> | null) => useStaffQuery<AuditView>(['audit', query], '/staff/audit-log/view', query ?? undefined, undefined, query !== null)
export const useAuditPeople = () => useStaffQuery<AuditPerson[]>(['audit-people'], '/staff/audit-log/people')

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
