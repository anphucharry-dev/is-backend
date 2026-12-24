import { ApiError, vietnamese, type ValidationDetail } from '../api/client'
import { useCategories } from '../api/hooks'
import type { DocumentTypeOut } from '../api/types'
import { Field } from '../components/Field'

/** One paper as typed in the form; `file_index` and the type are added when it is sent. */
export type Doc = { file: File | null; document_no: string; issuer: string; issue_date: string; expiry_date: string }
export const emptyDoc: Doc = { file: null, document_no: '', issuer: '', issue_date: '', expiry_date: '' }
export type Business = { legal_name: string; tax_code: string; business_type: string; business_address: string; representative_name: string; representative_id_no: string; attp_exempt_basis: string }
export const blankBusiness: Business = { legal_name: '', tax_code: '', business_type: 'HOUSEHOLD', business_address: '', representative_name: '', representative_id_no: '', attp_exempt_basis: '' }
export const BUSINESS_FIELDS = ['legal_name', 'tax_code', 'business_type', 'business_address', 'representative_name', 'representative_id_no', 'attp_exempt_basis', 'category_ids'] as const
export type ChosenDoc = { t: DocumentTypeOut; d: Doc }

const DOC_FIELD_ALIASES: Record<string, string> = {
  doc_number: 'document_no', document_no: 'document_no', issue_place: 'issuer', issuer: 'issuer', issue_date: 'issue_date', expiry_date: 'expiry_date', file: 'file', files: 'file',
}

export const neededTypes = (types: DocumentTypeOut[] | undefined, businessType: string) => (types ?? []).filter((t) => t.required_for.includes(businessType as 'HOUSEHOLD'))
export const chosenDocs = (needed: DocumentTypeOut[], docs: Record<number, Doc>): ChosenDoc[] =>
  needed.map((t) => ({ t, d: docs[t.doc_type_id] ?? emptyDoc })).filter((x) => x.d.file instanceof File && x.d.file.size > 0)

/** The `application` and `documents` parts of a round, as POST /sellers/register and /sellers/me/applications take them. */
export function roundPayload(f: Business, cats: number[], chosen: ChosenDoc[]) {
  return {
    application: {
      legal_name: f.legal_name.trim(), tax_code: f.tax_code.trim(), business_type: f.business_type, business_address: f.business_address.trim(),
      representative_name: f.representative_name.trim(), representative_id_no: f.representative_id_no.trim(),
      attp_exempt_basis: f.attp_exempt_basis.trim() || null, category_ids: cats,
    },
    documents: chosen.map((x, i) => ({ doc_type_id: x.t.doc_type_id, document_no: x.d.document_no.trim() || null, issuer: x.d.issuer.trim(), issue_date: x.d.issue_date, expiry_date: x.d.expiry_date || null, file_index: i })),
  }
}

/** Errors about one paper (documents.0.issue_date) go to that paper's fields; everything else stays with the form. */
export function splitDocErrors(err: unknown, chosen: ChosenDoc[], needed: DocumentTypeOut[]): { docErrors: Record<string, string>; rest: unknown } {
  const docErrors: Record<string, string> = {}
  if (!(err instanceof ApiError) || !(err.code === 'VALIDATION_ERROR' || err.status === 422) || !Array.isArray(err.details)) return { docErrors, rest: err }
  const remaining: ValidationDetail[] = []
  for (const raw of err.details) {
    if (!raw || typeof raw !== 'object') continue
    const item = raw as ValidationDetail
    const field = typeof item.field === 'string' ? item.field.trim() : ''
    const message = vietnamese(typeof item.message === 'string' ? item.message.trim() : '')
    if (!message) continue
    const m = field.match(/^documents(?:\.|\[)(\d+)\]?\.([a-zA-Z0-9_]+)$/)
    const leaf = m ? m[2] : (field.split('.').pop() ?? field)
    const at = m ? Number(m[1]) : leaf in DOC_FIELD_ALIASES ? 0 : -1
    const target = chosen[at]?.t ?? needed[at]
    if (target) docErrors[`${target.doc_type_id}_${DOC_FIELD_ALIASES[leaf] ?? leaf}`] = message
    else remaining.push(item)
  }
  return { docErrors, rest: new ApiError(err.status, err.code, err.message, remaining) }
}

/** Business details, categories and papers of one application round: the sign-up page and "Nộp hồ sơ bổ sung" share them. */
export function ApplicationFields({ f, set, fieldErrors, cats, held = [], toggle, needed, docs, setDoc, docErrors, docNote }: {
  f: Business
  set: (k: keyof Business) => (e: { target: { value: string } }) => void
  fieldErrors: Record<string, string>
  cats: number[]
  held?: number[]
  toggle: (id: number) => void
  needed: DocumentTypeOut[]
  docs: Record<number, Doc>
  setDoc: (id: number, patch: Partial<Doc>) => void
  docErrors: Record<string, string>
  docNote: string
}) {
  const categories = useCategories()
  return (
    <>
        <fieldset className="panel form">
          <legend>Hồ sơ kinh doanh</legend>
          <Field label="Loại hình" htmlFor="rg-type" error={fieldErrors.business_type}>
            <select id="rg-type" className={fieldErrors.business_type ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.business_type} value={f.business_type} onChange={set('business_type')}>
              <option value="HOUSEHOLD">Hộ kinh doanh</option>
              <option value="ENTERPRISE">Doanh nghiệp</option>
            </select>
          </Field>
          <Field label="Tên pháp lý" htmlFor="rg-legal" error={fieldErrors.legal_name}>
            <input id="rg-legal" className={fieldErrors.legal_name ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.legal_name} value={f.legal_name} onChange={set('legal_name')} required maxLength={150} />
          </Field>
          <Field label="Mã số thuế" htmlFor="rg-tax" hint="10 số, hoặc 10 số-3 số." error={fieldErrors.tax_code}>
            <input id="rg-tax" className={fieldErrors.tax_code ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.tax_code} value={f.tax_code} onChange={set('tax_code')} required pattern="\d{10}(-\d{3})?" />
          </Field>
          <Field label="Địa chỉ kinh doanh" htmlFor="rg-baddr" error={fieldErrors.business_address}>
            <input id="rg-baddr" className={fieldErrors.business_address ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.business_address} value={f.business_address} onChange={set('business_address')} required maxLength={255} />
          </Field>
          <Field label="Người đại diện" htmlFor="rg-rep" error={fieldErrors.representative_name}>
            <input id="rg-rep" className={fieldErrors.representative_name ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.representative_name} value={f.representative_name} onChange={set('representative_name')} required maxLength={100} />
          </Field>
          <Field label="Số CCCD/CMND người đại diện" htmlFor="rg-idno" hint="9 hoặc 12 số." error={fieldErrors.representative_id_no}>
            <input id="rg-idno" className={fieldErrors.representative_id_no ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.representative_id_no} value={f.representative_id_no} onChange={set('representative_id_no')} required pattern="\d{9}(\d{3})?" />
          </Field>
          <Field label="Căn cứ miễn giấy ATTP (nếu có)" htmlFor="rg-attp" error={fieldErrors.attp_exempt_basis}>
            <input id="rg-attp" className={fieldErrors.attp_exempt_basis ? 'border-red-500' : undefined} aria-invalid={!!fieldErrors.attp_exempt_basis} value={f.attp_exempt_basis} onChange={set('attp_exempt_basis')} maxLength={255} />
          </Field>
        </fieldset>
        <fieldset className="panel">
          <legend>Ngành hàng muốn bán</legend>
          <div className="chips-row">
            {(categories.data ?? []).map((c) => (
              <label key={c.category_id} className="check">
                <input type="checkbox" checked={cats.includes(c.category_id)} disabled={held.includes(c.category_id)} onChange={() => toggle(c.category_id)} /> {c.category_name}{held.includes(c.category_id) && <span className="muted"> (đang được bán)</span>}
              </label>
            ))}
          </div>
          {fieldErrors.category_ids && (
            <small className="err text-red-600" role="alert">
              {fieldErrors.category_ids}
            </small>
          )}
        </fieldset>
        <fieldset className="panel form">
          <legend>Giấy tờ</legend>
          <p className="muted">{docNote}</p>
          {needed.map((t) => {
            const d = docs[t.doc_type_id] ?? emptyDoc
            const id = `rg-doc-${t.doc_type_id}`
            const errFile = docErrors[`${t.doc_type_id}_file`]
            const errNo = docErrors[`${t.doc_type_id}_document_no`]
            const errIssuer = docErrors[`${t.doc_type_id}_issuer`]
            const errIssueDate = docErrors[`${t.doc_type_id}_issue_date`]
            const errExpiry = docErrors[`${t.doc_type_id}_expiry_date`]
            return (
              <div key={t.doc_type_id} className="doc-block">
                <b>{t.type_name}</b>
                <Field label="Tệp (PDF, JPG, PNG)" htmlFor={id} error={errFile}>
                  <input id={id} type="file" className={errFile ? 'border-red-500' : undefined} aria-invalid={!!errFile} accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => setDoc(t.doc_type_id, { file: e.target.files?.[0] ?? null })} />
                </Field>
                {d.file && (
                  <>
                    <Field label="Số giấy" htmlFor={id + '-no'} error={errNo}>
                      <input id={id + '-no'} className={errNo ? 'border-red-500' : undefined} aria-invalid={!!errNo} value={d.document_no} onChange={(e) => setDoc(t.doc_type_id, { document_no: e.target.value })} />
                    </Field>
                    <Field label="Nơi cấp" htmlFor={id + '-is'} error={errIssuer}>
                      <input id={id + '-is'} className={errIssuer ? 'border-red-500' : undefined} aria-invalid={!!errIssuer} value={d.issuer} onChange={(e) => setDoc(t.doc_type_id, { issuer: e.target.value })} required />
                    </Field>
                    <Field label="Ngày cấp" htmlFor={id + '-d'} error={errIssueDate}>
                      <input id={id + '-d'} type="date" className={errIssueDate ? 'border-red-500' : undefined} aria-invalid={!!errIssueDate} value={d.issue_date} onChange={(e) => setDoc(t.doc_type_id, { issue_date: e.target.value })} required />
                    </Field>
                    {t.has_expiry && (
                      <Field label="Ngày hết hạn" htmlFor={id + '-e'} error={errExpiry}>
                        <input id={id + '-e'} type="date" className={errExpiry ? 'border-red-500' : undefined} aria-invalid={!!errExpiry} value={d.expiry_date} onChange={(e) => setDoc(t.doc_type_id, { expiry_date: e.target.value })} />
                      </Field>
                    )}
                  </>
                )}
              </div>
            )
          })}
        </fieldset>
    </>
  )
}
