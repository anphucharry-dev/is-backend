import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { messageOf } from '../api/client'
import { useStaffApi } from '../api/staff'
import { useToast } from '../components/Toast'

/** Moderator's check of one uploaded document: valid or not, with where it was verified. */
export function DocCheck({ documentId }: { documentId: number }) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [source, setSource] = useState('')
  const check = useMutation({
    mutationFn: (result: 'VALID' | 'INVALID') => call(`/staff/documents/${documentId}/check`, { method: 'POST', json: { result, verify_source: source.trim() || null } }),
    onSuccess: () => { queries.invalidateQueries({ queryKey: ['staff'] }); toast('Đã ghi kết quả kiểm tra giấy tờ.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  return (
    <div className="check-cell">
      <input aria-label={`Nguồn đối chiếu cho giấy tờ ${documentId}`} placeholder="Nguồn đối chiếu (verify_source)" value={source} onChange={(e) => setSource(e.target.value)} />
      <div className="row-actions">
        <button type="button" className="btn btn-primary" disabled={check.isPending} onClick={() => check.mutate('VALID')}>Hợp lệ</button>
        <button type="button" className="btn btn-ghost" disabled={check.isPending} onClick={() => check.mutate('INVALID')}>Không hợp lệ</button>
      </div>
    </div>
  )
}
