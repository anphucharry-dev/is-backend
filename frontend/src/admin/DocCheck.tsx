import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { messageOf } from '../api/client'
import { useStaffApi } from '../api/staff'
import { useToast } from '../components/Toast'

/** Asks for a reason before a paper is marked invalid: the result goes to the audit log and cannot be undone. */
function InvalidDialog({ typeName, pending, onCancel, onConfirm }: { typeName: string; pending: boolean; onCancel: () => void; onConfirm: (reason: string) => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [reason, setReason] = useState('')
  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal()
  }, [])
  return (
    <dialog ref={ref} className="dialog" onClose={onCancel} aria-labelledby="invalid-title">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) onConfirm(reason.trim()) }}>
        <h2 id="invalid-title">Đánh dấu không hợp lệ?</h2>
        <p>
          <b>{typeName}</b>. Kết quả được ghi vào nhật ký và <b>không hoàn tác được</b>: người bán phải nộp giấy khác.
        </p>
        <label htmlFor="invalid-reason">Lý do (người bán sẽ thấy)</label>
        <textarea id="invalid-reason" rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} required placeholder="Ví dụ: tên trên giấy khác tên trong hồ sơ" />
        <div className="actions">
          <button type="submit" className="btn btn-danger" disabled={pending || !reason.trim()}>Xác nhận không hợp lệ</button>
          <button type="button" className="btn btn-ghost" onClick={onCancel}>Quay lại</button>
        </div>
      </form>
    </dialog>
  )
}

/** Moderator's check of one uploaded document: valid (with where it was verified) or invalid (with a reason). */
export function DocCheck({ documentId, typeName }: { documentId: number; typeName: string }) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [source, setSource] = useState('')
  const [asked, setAsked] = useState(false)
  const [refusing, setRefusing] = useState(false)
  const check = useMutation({
    mutationFn: (body: { result: 'VALID' | 'INVALID'; verify_source?: string; reason?: string }) => call(`/staff/documents/${documentId}/check`, { method: 'POST', json: body }),
    onSuccess: () => { setRefusing(false); toast('Đã ghi kết quả kiểm tra giấy tờ.') },
    onError: (e) => toast(messageOf(e), 'error'),
    onSettled: () => queries.invalidateQueries({ queryKey: ['staff'] }),
  })
  const missing = asked && !source.trim()
  const inputId = `src-${documentId}`
  return (
    <div className="check-cell">
      <label htmlFor={inputId}>Nguồn đối chiếu</label>
      <input id={inputId} placeholder="Ví dụ: Cổng thông tin đăng ký kinh doanh" maxLength={255} value={source} onChange={(e) => setSource(e.target.value)} aria-invalid={missing} aria-describedby={missing ? `${inputId}-err` : undefined} />
      {missing && <small className="err" id={`${inputId}-err`} role="alert">Nhập nơi bạn đã đối chiếu trước khi chọn Hợp lệ.</small>}
      <div className="row-actions">
        <button type="button" className="btn btn-primary" disabled={check.isPending} onClick={() => { setAsked(true); if (source.trim()) check.mutate({ result: 'VALID', verify_source: source.trim() }) }}>Hợp lệ</button>
        <button type="button" className="btn btn-ghost" disabled={check.isPending} onClick={() => setRefusing(true)}>Không hợp lệ…</button>
      </div>
      {refusing && <InvalidDialog typeName={typeName} pending={check.isPending} onCancel={() => setRefusing(false)} onConfirm={(reason) => check.mutate({ result: 'INVALID', reason })} />}
    </div>
  )
}
