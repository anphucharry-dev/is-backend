import { describe, expect, it } from 'vitest'
import { hasSentence, reasonText, sentence, valueLines, valuesOf } from './auditView'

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
  it('says raw dates and amounts of the system the way people write them', () => {
    expect(reasonText('amount 159000 differs from 160000')).toBe('Cổng báo số tiền 159.000đ, khác số tiền 160.000đ của giao dịch.')
    expect(reasonText('Giấy tờ bắt buộc “Giấy phép” đã hết hạn ngày 2026-12-01')).toBe('Giấy tờ bắt buộc “Giấy phép” đã hết hạn ngày 01/12/2026.')
    expect(reasonText('Giao lại ngày 2026-12-01')).toBe('Giao lại ngày 2026-12-01')
  })
  it('shows stored values with names, dates and amounts; a key it does not know stays as it is', () => {
    expect([valueLines(null, 'BUYER'), valueLines('ACTIVE', 'BUYER'), valueLines(json({ phone: '(đã ẩn)', new_key: [1, 2], reason: null }), 'BUYER')]).toEqual([[], ['ACTIVE'], ['Số điện thoại: (đã ẩn)', 'new_key: 1, 2', 'Lý do: không có']])
    expect(valueLines(json({ amount: 80000, max_amount: null, expiry_date: '2026-12-01', event_time: '2026-12-01T09:05:00', conflict_flag: false }), 'REFUND'))
      .toEqual(['Số tiền: 80.000đ', 'Hạn mức: không giới hạn', 'Ngày hết hạn: 01/12/2026', 'Lúc: 01/12/2026 09:05', 'Nhãn mâu thuẫn với khai báo: không'])
  })
  it('reads a status by the kind of thing it belongs to', () => {
    const of = (entity: string, status: string) => valueLines(json({ status }), entity)[0]
    expect([of('REFUND', 'FAILED'), of('COMPLAINT', 'OPEN'), of('MEASURE', 'APPLIED'), of('NEW_KIND', 'OPEN')])
      .toEqual(['Trạng thái: Chuyển tiền lỗi, cần chuyển lại', 'Trạng thái: Đã tiếp nhận', 'Trạng thái: Đang áp dụng', 'Trạng thái: OPEN'])
    expect(valueLines(json({ categories: [{ category_id: 1, status: 'GRANTED', reason: null }, { category_id: 2, status: 'REFUSED', reason: 'Thiếu giấy' }] }), 'SELLER_APPLICATION'))
      .toEqual(['Nhóm hàng: mã nhóm hàng 1, trạng thái đã cấp; mã nhóm hàng 2, trạng thái chưa cấp, lý do Thiếu giấy'])
  })
})
