import type { SellerDocumentOut } from '../api/types'

/** What the seller can do with the newest version of a product. Only a draft can be changed or submitted. One click opens
 *  a draft copied from it (photos, declaration, papers): `open` after a decision, `withdraw` while it waits for one. */
export type VersionStep = { editable: boolean; next: 'open' | 'withdraw' | null; note: string | null; button: string }

export function versionStep(status: string): VersionStep {
  if (status === 'DRAFT') return { editable: true, next: null, note: null, button: '' }
  if (status === 'NEED_MORE')
    return {
      editable: false, next: 'open', button: 'Sửa và nộp lại',
      note: 'Nhân viên cần bạn bổ sung (xem Kết quả duyệt). Bấm “Sửa và nộp lại”: nội dung, ảnh và giấy tờ được giữ nguyên, bạn chỉ sửa phần còn thiếu.',
    }
  if (status === 'PENDING')
    return {
      editable: false, next: 'withdraw', button: 'Rút lại để sửa',
      note: 'Bản này đang chờ duyệt. Nếu cần sửa, bấm “Rút lại để sửa”: nội dung, ảnh và giấy tờ được giữ nguyên, sửa xong bạn phải nộp duyệt lại.',
    }
  if (status === 'REJECTED')
    return { editable: false, next: 'open', button: 'Sửa và nộp lại', note: 'Bản này bị từ chối (xem Kết quả duyệt). Bấm “Sửa và nộp lại” để sửa trên nội dung đã khai.' }
  return { editable: false, next: status === 'APPROVED' ? 'open' : null, button: 'Tạo phiên bản mới', note: 'Bản này đã có kết quả duyệt nên không sửa được. Muốn đổi nội dung, tạo phiên bản mới.' }
}

/** The draft on top takes the place of a version that was withdrawn, refused or sent back: it has to be submitted again. */
export function isResubmission(versions: readonly { version_no: number; review_status: string }[]): boolean {
  const [latest, before] = [...versions].sort((a, b) => b.version_no - a.version_no)
  return latest?.review_status === 'DRAFT' && !!before && before.review_status !== 'APPROVED'
}

/** Papers of the shop worth offering again: not on this version, and not refused or expired. */
export function reusablePapers(mine: SellerDocumentOut[], attached: number[], productTypes: ReadonlySet<number>, today: string): SellerDocumentOut[] {
  return mine.filter((d) => productTypes.has(d.doc_type_id) && !d.application_id && !attached.includes(d.document_id)
    && ['UNCHECKED', 'VALID'].includes(d.check_status) && (!d.expiry_date || d.expiry_date >= today))
}
