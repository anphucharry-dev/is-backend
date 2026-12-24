import { expect, it } from 'vitest'
import { pickReason, withoutCommon } from './reasons'

const common = ['Ảnh mờ', 'Hết hạn'], limit = { min: 3, max: 30 }

it('fills an empty box and swaps one common reason for another', () => {
  expect(pickReason(' ', 'Ảnh mờ', common, limit)).toBe('Ảnh mờ')
  expect(pickReason('Ảnh mờ', 'Hết hạn', common, limit)).toBe('Hết hạn')
})
it('drops the common reasons of another choice and keeps typed words', () => {
  expect(withoutCommon('Ảnh mờ', common)).toBe('')
  expect(withoutCommon('Sai tên. Hết hạn', common)).toBe('Sai tên.')
  expect(withoutCommon('Sai tên. Hết hạn. Ảnh mờ', common)).toBe('Sai tên. Hết hạn.')
  for (const own of ['Sai tên ', 'Giấy đã Hết hạn', 'Ảnh mờ ở góc trái', '']) expect(withoutCommon(own, common)).toBe(own)
})
it('never loses typed words', () => {
  expect(pickReason('Sai tên', 'Hết hạn', common, limit)).toBe('Sai tên. Hết hạn')
  expect(pickReason('Sai tên. Hết hạn', 'Hết hạn', common, limit)).toBe('Sai tên. Hết hạn')
  expect(pickReason('Một lý do đã khá dài rồi nhé', 'Hết hạn', common, limit)).toBe('Một lý do đã khá dài rồi nhé')
})
