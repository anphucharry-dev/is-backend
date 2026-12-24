import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useDocumentTypes, useSellerApi } from '../api/seller'
import type { ApplicationOut } from '../api/types'
import { useToast } from '../components/Toast'
import { useFormErrors } from '../lib/useFormErrors'
import { ApplicationFields, BUSINESS_FIELDS, chosenDocs, emptyDoc, neededTypes, roundPayload, splitDocErrors, type Business, type Doc } from './ApplicationFields'

/** The next application round (UC01): sent after "Cần bổ sung" or a refusal, or to add papers left out at sign-up.
 *  Papers already accepted stay with the shop, so only the ones that are missing or were refused are needed. */
export function ResubmitForm({ latest, held, ask, onDone }: {
  latest: ApplicationOut
  /** Categories the shop sells in now: always part of the next round, so it cannot lose one by asking for another. */
  held: number[]
  /** The category the shop pressed "Xin lại" on. */
  ask: number | null
  onDone: () => void
}) {
  const types = useDocumentTypes('SELLER')
  const call = useSellerApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [f, setF] = useState<Business>({
    legal_name: latest.legal_name, tax_code: latest.tax_code, business_type: latest.business_type, business_address: latest.business_address,
    representative_name: latest.representative_name, representative_id_no: '', attp_exempt_basis: latest.attp_exempt_basis ?? '',
  })
  const [cats, setCats] = useState<number[]>([...new Set([...held, ...latest.scopes.map((s) => s.category_id), ...(ask === null ? [] : [ask])])])
  const [docs, setDocs] = useState<Record<number, Doc>>({})
  const [docErrors, setDocErrors] = useState<Record<string, string>>({})
  const { fieldErrors, unmappedErrors, generalError, clearAll, clearField, applyError } = useFormErrors({ knownFields: BUSINESS_FIELDS })
  const needed = neededTypes(types.data, f.business_type)
  const chosen = chosenDocs(needed, docs)
  const send = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.set('data', JSON.stringify(roundPayload(f, cats, chosen)))
      for (const x of chosen) form.append('files', x.d.file!)
      return call('/sellers/me/applications', { method: 'POST', form })
    },
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['seller'] })
      toast('Đã gửi hồ sơ bổ sung. Nhân viên sẽ xem xét.')
      onDone()
    },
    onError: (err) => {
      const { docErrors: found, rest } = splitDocErrors(err, chosen, needed)
      setDocErrors(found)
      applyError(rest)
    },
  })
  return (
    <form className="form" onSubmit={(e) => { e.preventDefault(); clearAll(); setDocErrors({}); send.mutate() }}>
      <ApplicationFields
        f={f}
        set={(k) => (e) => { clearField(k); setF((s) => ({ ...s, [k]: e.target.value })) }}
        fieldErrors={fieldErrors}
        cats={cats}
        held={held}
        toggle={(id) => { clearField('category_ids'); setCats((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id])) }}
        needed={needed}
        docs={docs}
        setDoc={(id, patch) => setDocs((d) => ({ ...d, [id]: { ...(d[id] ?? emptyDoc), ...patch } }))}
        docErrors={docErrors}
        docNote="Chỉ cần nộp giấy còn thiếu, hết hạn hoặc bị đánh dấu không hợp lệ. Giấy đã được xác nhận hợp lệ vẫn được giữ."
      />
      {[...unmappedErrors, ...(generalError ? [generalError] : [])].map((m) => <p key={m} className="err" role="alert">{m}</p>)}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={send.isPending || cats.length === 0}>{send.isPending ? 'Đang gửi hồ sơ…' : 'Gửi hồ sơ bổ sung'}</button>
        <button type="button" className="btn btn-ghost" onClick={onDone}>Để sau</button>
      </div>
    </form>
  )
}
