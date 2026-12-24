import { describe, expect, it } from 'vitest'
import type { MeasureDetailOut, MeasureTarget } from '../api/types'
import { applyEffect, caseBatch, hideClosed, lockClosed, passesOn, SEND_UP, submitLabel, what } from './measureView'

const batch = { batch_id: 1, batch_code: 'L01', expiry_date: '2027-01-01', quantity_on_hand: 5, is_locked: false, live_measure_id: null, open_orders: 2, lock_now: true, in_case: true }
const product: MeasureTarget = { product_id: 1, product_name: 'Chà bông nấm', barcode: null, seller_id: 1, shop_name: 'Chay An', image_id: null, staff_hidden: false, live_measure_id: null, open_orders: 4, hide_now: false, in_case: true, batches: [batch] }
const made = (action: 'HIDE_PRODUCT' | 'LOCK_BATCH', verification: string | null) =>
  ({ action, case: verification && { status: 'RESOLVED', verification } }) as Pick<MeasureDetailOut, 'action' | 'case'>

describe('a measure in words', () => {
  it('names the product or the batch', () => {
    expect([what({ action: 'HIDE_PRODUCT', batch_code: null }), what({ action: 'LOCK_BATCH', batch_code: 'L01' })]).toEqual(['Ẩn cả sản phẩm', 'Khóa lô L01'])
  })
  it('counts the open orders', () => {
    expect(applyEffect('HIDE_PRODUCT', null, 4)).toContain('4 đơn đang mở không bị hủy')
    expect(applyEffect('LOCK_BATCH', 'L01', 0)).toContain('Lô L01 không bán được nữa. Sản phẩm vẫn bán nếu còn lô khác. 0 đơn đã giữ hàng')
  })
  it('promises "ngay" only for what applies at once', () => {
    expect([submitLabel(product, null), submitLabel({ ...product, hide_now: true }, null)]).toEqual([SEND_UP, 'Ẩn sản phẩm ngay'])
    expect([submitLabel(product, batch), submitLabel(product, { ...batch, lock_now: false })]).toEqual(['Khóa lô ngay', SEND_UP])
  })
  it('closes what already has a measure', () => {
    expect([hideClosed(product), lockClosed(batch)]).toEqual([null, null])
    expect(hideClosed({ ...product, live_measure_id: 3 })).not.toBeNull()
    expect([lockClosed({ ...batch, is_locked: true, live_measure_id: 2 }), lockClosed({ ...batch, live_measure_id: 2 })]).toEqual(['đang bị khóa', 'đã có đề xuất chờ quyết định'])
  })
  it('fills in the batch of a case only when one can be meant', () => {
    const other = { ...batch, batch_id: 2 }
    expect(caseBatch({ ...product, batches: [batch, { ...other, in_case: false }] })).toBe(batch)
    expect(caseBatch({ ...product, batches: [batch, { ...other, is_locked: true }] })).toBe(batch)
    expect([caseBatch({ ...product, batches: [batch, other] }), caseBatch({ ...product, batches: [{ ...batch, live_measure_id: 5 }] }), caseBatch({ ...product, batches: [{ ...batch, in_case: false }] })]).toEqual([null, null, null])
  })
  it('knows when a decision goes to the Administrator', () => {
    const support = ['MEASURE_PROPOSE', 'MEASURE_DECIDE']
    expect([passesOn(made('LOCK_BATCH', 'CONFIRMED'), support), passesOn(made('HIDE_PRODUCT', 'CONFIRMED'), support), passesOn(made('LOCK_BATCH', null), support)]).toEqual([false, true, true])
    expect(passesOn(made('HIDE_PRODUCT', null), ['MEASURE_DECIDE', 'MEASURE_ESCALATED'])).toBe(false)
  })
})
