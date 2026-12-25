import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, messageOf } from '../api/client'
import { useStaffApi } from '../api/staff'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { ReasonField } from '../components/ReasonField'
import { useToast } from '../components/Toast'
import { PAPER_REASONS } from '../lib/commonReasons'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { paperId } from '../lib/reviewView'
import { useSingle } from '../lib/useSingle'

/** Moderator's check of one uploaded document: valid (with where it was verified) or invalid (with a reason, asked in a
 *  dialog: the result goes to the audit log and cannot be undone). */
export function DocCheck({ documentId, typeName }: { documentId: number; typeName: string }) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [source, setSource] = useState('')
  const [asked, setAsked] = useState(false)
  const [refusing, setRefusing] = useState(false)
  const [reason, setReason] = useState('')
  const check = useMutation({
    mutationFn: (body: { result: 'VALID' | 'INVALID'; verify_source?: string; reason?: string }) => call(`/staff/documents/${documentId}/check`, { method: 'POST', json: body }),
    onSuccess: async (_, body) => {
      await queries.invalidateQueries({ queryKey: ['staff'] })
      setRefusing(false)
      toast(body.result === 'VALID' ? 'Đã ghi: giấy tờ hợp lệ.' : 'Đã ghi: giấy tờ không hợp lệ.')
      focusResult(`#${paperId(documentId)}`)
    },
    // Checked by a colleague meanwhile: this box goes away with its dialog, so the reason is also said here.
    onError: (e) => { if (e instanceof ApiError && e.status === 409) toast(messageOf(e), 'error'); return queries.invalidateQueries({ queryKey: ['staff'] }) },
  })
  const send = useSingle(check.mutate)
  const error = check.isError ? messageOf(check.error) : null
  const missing = asked && !source.trim()
  const inputId = `src-${documentId}`
  return (
    <div className="check-cell">
      <label htmlFor={inputId}>Nguồn đối chiếu</label>
      <input id={inputId} placeholder="Ví dụ: Cổng thông tin đăng ký kinh doanh" maxLength={255} value={source} onChange={(e) => setSource(e.target.value)} aria-invalid={missing} aria-describedby={missing ? `${inputId}-err` : undefined} />
      {missing && <small className="err" id={`${inputId}-err`} role="alert">Nhập nơi bạn đã đối chiếu trước khi chọn Hợp lệ.</small>}
      {error && !refusing && <small className="err" role="alert">{error}</small>}
      <div className="row-actions">
        <button type="button" className="btn btn-primary" disabled={check.isPending} onClick={() => { setAsked(true); if (source.trim()) send({ result: 'VALID', verify_source: source.trim() }) }}>Hợp lệ</button>
        <button type="button" className="btn btn-ghost" disabled={check.isPending} onClick={() => { check.reset(); setRefusing(true) }}>Không hợp lệ…</button>
      </div>
      {refusing && (
        <ConfirmDialog title="Đánh dấu không hợp lệ?" action="Đánh dấu không hợp lệ" danger pending={check.isPending} stop={tooShort(reason, LIMITS.staff_reason, 'Lý do')} error={error}
          onConfirm={() => check.mutate({ result: 'INVALID', reason: reason.trim() })} onClose={() => setRefusing(false)}>
          <p><b>{typeName}</b>. Kết quả được ghi vào nhật ký và <b>không hoàn tác được</b>: người bán phải nộp giấy khác.</p>
          <ReasonField id={`invalid-${documentId}`} label="Lý do (bắt buộc, người bán đọc được)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={PAPER_REASONS} />
        </ConfirmDialog>
      )}
    </div>
  )
}
