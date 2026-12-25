import { describe, expect, it } from 'vitest'
import { hasSentence, rawLines, reasonText, sentence, valuesOf } from './auditView'

type Row = Parameters<typeof sentence>[0]
const row = (entity_name: string, action: string, subject: string | null = null, more: Partial<Row> = {}): Row =>
  ({ actor_type: 'STAFF', actor_name: 'Kiểm duyệt demo', entity_name, action, subject, old_value: null, new_value: null, ...more })
const json = (v: unknown) => JSON.stringify(v)

describe('a line of the log', () => {
  it('reads as a sentence with names', () => {
    expect(sentence(row('SELLER_APPLICATION', 'APPROVE', 'Bếp Thử'))).toBe('Kiểm duyệt demo đã duyệt hồ sơ của Bếp Thử')
    expect(sentence(row('MEASURE', 'PROPOSE', 'Nước tương', { new_value: json({ action: 'HIDE_PRODUCT' }) }))).toBe('Kiểm duyệt demo đã đề xuất ẩn sản phẩm Nước tương')
    expect(sentence(row('SHOP_ORDER', 'CANCEL', 'đơn #5 (Bếp Thử)', { actor_type: 'SYSTEM', actor_name: null }))).toBe('Hệ thống đã hủy đơn #5 (Bếp Thử)')
    expect(sentence(row('PRODUCT', 'PRICE_CHANGE', 'Nước tương', { actor_type: 'SELLER', actor_name: 'Bếp Thử', old_value: json({ current_price: '32000' }), new_value: json({ current_price: 35000 }) })))
      .toBe('Cửa hàng Bếp Thử đã đổi giá sản phẩm Nước tương từ 32.000đ thành 35.000đ')
    expect(sentence(row('ROLE_PERMISSION', 'REVOKE', 'Support', { old_value: json({ permission: 'REFUND_APPROVE' }) }))).toBe('Kiểm duyệt demo đã thu hồi quyền “Duyệt hoàn tiền” của vai trò Nhân viên hỗ trợ')
    expect(sentence(row('SELLER', 'STATUS_CHANGE', 'Bếp Thử', { new_value: json({ selling_status: 'SUSPENDED', decision: 'SUSPEND' }) }))).toBe('Kiểm duyệt demo đã đình chỉ cửa hàng Bếp Thử')
  })
  it('stays a sentence without codes for what it does not know', () => {
    expect(sentence(row('PRODUCT', 'NEW_ACTION', 'Nước tương'))).toBe('Kiểm duyệt demo đã thay đổi sản phẩm Nước tương')
    expect([hasSentence(row('PRODUCT', 'NEW_ACTION')), hasSentence(row('PRODUCT', 'CREATE'))]).toEqual([false, true])
    expect(sentence(row('NEW_KIND', 'NEW_ACTION', null, { actor_type: 'BUYER', actor_name: 'Người mua #3' }))).toBe('Người mua #3 đã thay đổi một mục')
    expect(sentence(row('PRODUCT', 'CREATE'))).toBe('Kiểm duyệt demo đã tạo sản phẩm')
    for (const v of [null, 'ACTIVE', '[1]', '{bad']) expect(valuesOf(v)).toEqual({})
  })
  it('keeps what a person typed and translates what the system wrote', () => {
    expect([reasonText('<b>Gọi</b> version 2 approved'), reasonText('version 2 approved')]).toEqual(['<b>Gọi</b> version 2 approved', 'Bản 2 đã được duyệt.'])
  })
  it('shows stored values as they are', () => {
    expect([rawLines(null), rawLines('ACTIVE'), rawLines(json({ phone: '(đã ẩn)', files: [1, 2], old: null }))]).toEqual([[], ['ACTIVE'], ['phone: (đã ẩn)', 'files: [1,2]', 'old: null']])
  })
})
