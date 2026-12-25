import { expect, it } from 'vitest'
import { restoreClosed, suspendEffect } from './sellerView'

const shop = { selling_status: 'ACTIVE', products_on_sale: 12, open_orders: 3, missing_documents: [] }

it('counts what a suspension touches', () => {
  expect(suspendEffect(shop)).toBe('12 sản phẩm sẽ không còn hiện với người mua. 3 đơn đang mở không bị hủy: cửa hàng vẫn phải xử lý tiếp. Có thể khôi phục sau.')
  expect(suspendEffect({ ...shop, selling_status: 'TEMP_SUSPENDED', products_on_sale: 0 })).toMatch(/^Sản phẩm của cửa hàng hiện đã không hiển thị\. 3 đơn/)
})
it('closes the restoring while a paper is missing', () => {
  expect(restoreClosed(shop)).toBeNull()
  expect(restoreClosed({ ...shop, missing_documents: [{ doc_type_id: 1, type_name: 'ATTP', state: 'EXPIRED' }] })).toContain('thiếu giấy tờ')
})
