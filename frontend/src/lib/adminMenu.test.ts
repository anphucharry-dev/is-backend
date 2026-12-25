import { describe, expect, it } from 'vitest'
import type { StaffBadges } from '../api/types'
import { ADMIN_MENU, badgeCount, casePath, landing, mayOpen, visibleMenu } from './adminMenu'

const MODERATOR = ['SELLER_REVIEW', 'DOCUMENT_CHECK', 'PRODUCT_REVIEW', 'SELLER_RESTORE', 'WORKQUEUE_VIEW', 'COMPLAINT_HANDLE', 'REFUND_APPROVE']
const SUPPORT = ['COMPLAINT_HANDLE', 'REFUND_APPROVE', 'MEASURE_PROPOSE', 'MEASURE_DECIDE', 'WORKQUEUE_VIEW', 'PAYMENT_RECONCILE']
const seen = (permissions: string[]) => visibleMenu(permissions).map((g) => [g.group, ...g.pages.map((p) => p.label)])

describe('the staff menu', () => {
  it('shows a person only what their permissions allow, without empty groups', () => {
    expect(seen(MODERATOR)).toEqual([['Tổng quan', 'Tổng quan'], ['Xét duyệt', 'Hồ sơ người bán', 'Phiên bản sản phẩm'], ['Xử lý', 'Khiếu nại', 'Hoàn tiền'], ['Quản lý', 'Người bán']])
    expect(seen(SUPPORT)).toEqual([['Tổng quan', 'Tổng quan'], ['Xử lý', 'Khiếu nại', 'Sản phẩm vi phạm', 'Hoàn tiền & đối soát']])
    expect(seen(['PRODUCT_REVIEW'])).toEqual([['Xét duyệt', 'Phiên bản sản phẩm']])
    expect(seen(['PAYMENT_RECONCILE'])).toEqual([['Xử lý', 'Đối soát']])
    expect(seen([])).toEqual([])
  })
  it('never asks for a role name', () => {
    for (const page of ADMIN_MENU.flatMap((g) => g.pages)) for (const code of page.needs) expect(code).toMatch(/^[A-Z]+_[A-Z]+$/)
  })
  it('guards a page, its cases and its filters alike', () => {
    for (const path of ['/admin/khieu-nai', '/admin/khieu-nai/5', '/admin/khieu-nai?trang-thai=ALL']) {
      expect([mayOpen(path, SUPPORT), mayOpen(path, ['PRODUCT_REVIEW'])]).toEqual([true, false])
    }
    expect(mayOpen('/admin/khong-co', MODERATOR)).toBe(false)
    expect(mayOpen('/admin', ['PRODUCT_REVIEW'])).toBe(false)
  })
  it('lands on the start page, else on the first page that opens', () => {
    expect([landing(MODERATOR), landing(['REPORT_VIEW']), landing(['REFUND_APPROVE']), landing([])]).toEqual(['/admin', '/admin', '/admin/khieu-nai', null])
  })
  it('counts nothing for a missing number', () => {
    const page = ADMIN_MENU[1].pages[0]
    const none = { applications: null } as StaffBadges
    expect([badgeCount(page, undefined), badgeCount(page, none), badgeCount(page, { ...none, applications: 3 })]).toEqual([0, 0, 3])
  })
  it('links to a case only when the person may open it', () => {
    expect(casePath({ kind: 'version', id: 4 }, MODERATOR)).toBe('/admin/phien-ban-san-pham/4')
    expect(casePath({ kind: 'version', id: 4 }, SUPPORT)).toBeNull()
    expect(casePath({ kind: 'measure', id: 7 }, SUPPORT)).toBe('/admin/san-pham-vi-pham/7')
    expect([casePath({ kind: 'seller', id: 2 }, MODERATOR), casePath({ kind: 'seller', id: 2 }, SUPPORT)]).toEqual(['/admin/nguoi-ban/2', null])
    expect(casePath({ kind: 'refund', id: 2 }, SUPPORT, 'FAILED')).toBe('/admin/hoan-tien?muc=hoan-tien&trang-thai=loi')
    expect([casePath({ kind: 'payment', id: 2 }, SUPPORT), casePath({ kind: 'payment', id: 2 }, ['PRODUCT_REVIEW'])]).toEqual(['/admin/hoan-tien?muc=doi-soat', null])
    expect(casePath({ kind: 'unknown', id: 4 }, MODERATOR)).toBeNull()
  })
})
