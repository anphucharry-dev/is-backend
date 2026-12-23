import type { SellerDocumentOut } from '../api/types'

/** What the seller can do with the newest version of a product. Only a draft can be changed or submitted; after a
 *  decision the next step is a new version, which starts as a copy (photos, declaration, papers). */
export type VersionStep = { editable: boolean; canOpenNew: boolean; note: string | null; button: string }

export function versionStep(status: string): VersionStep {
  if (status === 'DRAFT') return { editable: true, canOpenNew: false, note: null, button: '' }
  if (status === 'NEED_MORE')
    return {
      editable: false, canOpenNew: true, button: 'Tạo phiên bản để bổ sung',
      note: 'Nhân viên cần bạn bổ sung (xem Kết quả duyệt). Tạo phiên bản mới: nội dung, ảnh và giấy tờ được chép sang, bạn sửa phần còn thiếu rồi nộp lại.',
    }
  if (status === 'PENDING') return { editable: false, canOpenNew: false, button: '', note: 'Bản này đang chờ duyệt nên không sửa được.' }
  return { editable: false, canOpenNew: ['APPROVED', 'REJECTED'].includes(status), button: 'Tạo phiên bản mới', note: 'Bản này đã có kết quả duyệt nên không sửa được. Muốn đổi nội dung, tạo phiên bản mới.' }
}

/** Papers of the shop worth offering again: not on this version, and not refused or expired. */
export function reusablePapers(mine: SellerDocumentOut[], attached: number[], productTypes: ReadonlySet<number>, today: string): SellerDocumentOut[] {
  return mine.filter((d) => productTypes.has(d.doc_type_id) && !d.application_id && !attached.includes(d.document_id)
    && ['UNCHECKED', 'VALID'].includes(d.check_status) && (!d.expiry_date || d.expiry_date >= today))
}
