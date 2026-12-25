import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useMeasureTargets, useStaffApi, useStaffMe } from '../api/staff'
import type { MeasureDetailOut } from '../api/types'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { NoPermission } from '../components/NoPermission'
import { Pager } from '../components/Pager'
import { MeasurePhoto, ProductPhoto } from '../components/ProductPhoto'
import { ReasonField } from '../components/ReasonField'
import { Empty, QueryState } from '../components/States'
import { useToast } from '../components/Toast'
import { WAITING_TAB } from '../lib/adminMenu'
import { MEASURE_REASONS } from '../lib/commonReasons'
import { day } from '../lib/format'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { applyEffect, caseBatch, hideClosed, lockClosed, measureOf, SEND_UP, SEND_UP_EFFECT, submitLabel, type Action } from '../lib/measureView'
import { PAGE_SIZE, useAddress } from '../lib/useAddress'

/** From a confirmed case (?khieu-nai=ID) or from a search: choose the product, hide it or lock one batch, say why. */
export function NewMeasure() {
  const may = (useStaffMe().data?.permissions ?? []).includes('MEASURE_PROPOSE')
  return may ? <Form /> : <NoPermission />
}

function Form() {
  const { params, set, page, setPage } = useAddress()
  const caseId = Number(params.get('khieu-nai')) || null
  const q = (params.get('tim') ?? '').trim().slice(0, 100)
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const { state } = useLocation()  // the filter of the complaint list, for the way back
  const found = useMeasureTargets(caseId ? { complaint_id: String(caseId), page: String(page) } : q.length >= 2 ? { q, page: String(page) } : null)
  const [productId, setProductId] = useState<number | null>(null)
  const [action, setAction] = useState<Action | null>(null)
  const [batchId, setBatchId] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const [asking, setAsking] = useState(false)
  const items = found.data?.items ?? []
  // From a case the product complained about stands first and is chosen, and so is the only batch that can be the one.
  const product = items.find((p) => p.product_id === productId) ?? (caseId && productId === null && page === 1 ? items[0] : undefined)
  const batch = action === 'LOCK_BATCH' ? (product?.batches.find((b) => b.batch_id === batchId) ?? (product && batchId === null ? caseBatch(product) : null)) : null
  const send = useMutation({
    mutationFn: () => call<MeasureDetailOut>('/staff/measures/submit', { method: 'POST', json: {
      action, reason: reason.trim(), complaint_id: caseId, ...(action === 'LOCK_BATCH' ? { batch_id: batch!.batch_id } : { product_id: product!.product_id }) } }),
    onSuccess: (m) => {
      queries.invalidateQueries({ queryKey: ['staff', 'measures'] })
      toast(m.status === 'APPLIED' ? 'Đã áp dụng biện pháp.' : 'Đã gửi đề xuất, chờ quyết định.')
      navigate(`/admin/san-pham-vi-pham/${m.measure_id}`, { replace: true })
      focusResult('#measure-title')
    },
    onSettled: () => queries.invalidateQueries({ queryKey: ['staff', 'measure-targets'] }),
  })
  const pick = (id: number) => { setProductId(id); setBatchId(null) }
  const closed = product && (action === 'HIDE_PRODUCT' ? hideClosed(product) : batch && lockClosed(batch) ? `Lô ${batch.batch_code} ${lockClosed(batch)}.` : null)
  const stop = !product ? 'Chọn một sản phẩm.' : !action ? 'Chọn ẩn cả sản phẩm hoặc khóa một lô.' : closed || (action === 'LOCK_BATCH' && !batch ? 'Chọn lô hàng cần khóa.' : tooShort(reason, LIMITS.staff_reason, 'Lý do'))
  const label = product && action && (action === 'HIDE_PRODUCT' || batch) ? submitLabel(product, batch) : 'Đề xuất biện pháp'
  const now = !!product && !!action && (action === 'HIDE_PRODUCT' || !!batch) && label !== SEND_UP
  return (
    <div className="wrap">
      <p>{state?.from === WAITING_TAB ? <Link to={`/admin/san-pham-vi-pham${state.back}`}>← Khiếu nại đúng, chưa có biện pháp</Link> : <Link to={caseId ? `/admin/khieu-nai/${caseId}` : '/admin/san-pham-vi-pham'} state={state}>{caseId ? '← Về khiếu nại' : '← Sản phẩm vi phạm'}</Link>}</p>
      <h1>Đề xuất biện pháp</h1>
      <p className="muted">{caseId ? 'Các sản phẩm trong đơn hàng của khiếu nại; sản phẩm bị khiếu nại đứng đầu.' : 'Tìm sản phẩm có vấn đề. Nếu có khiếu nại đúng về sản phẩm này, hãy bắt đầu từ trang khiếu nại đó.'}</p>
      {!caseId && (
        <form key={q} className="filters-row" role="search" onSubmit={(e) => { e.preventDefault(); setProductId(null); set({ tim: String(new FormData(e.currentTarget).get('tim')).trim() || null }) }}>
          <span className="inline-field">
            <label htmlFor="target-q">Tìm theo tên sản phẩm, mã vạch hoặc cửa hàng</label>{' '}
            <input id="target-q" name="tim" type="search" minLength={2} maxLength={100} required defaultValue={q} />{' '}
            <button type="submit" className="btn btn-primary">Tìm</button>
          </span>
        </form>
      )}
      <QueryState q={found} />
      {found.data && items.length === 0 && <Empty title="Không tìm thấy sản phẩm nào">{!caseId && 'Thử một phần của tên, hoặc nhập đủ mã vạch.'}</Empty>}
      {items.length > 0 && (
        <form className="panel form" onSubmit={(e) => { e.preventDefault(); if (!stop) { send.reset(); setAsking(true) } }}>
          <fieldset className="pick">
            <legend>1. Sản phẩm</legend>
            {items.map((p) => (
              <label key={p.product_id} className={product === p ? 'on' : ''}>
                <input type="radio" name="product" checked={product === p} onChange={() => pick(p.product_id)} />
                {p.image_id === null && measureOf(p) ? <MeasurePhoto id={measureOf(p)!} /> : <ProductPhoto imageId={p.image_id} />}
                <span>{p.product_name}<span className="muted block">{p.shop_name}{p.barcode && ` · mã vạch ${p.barcode}`}</span>{p.staff_hidden && <span className="muted block">Đang bị ẩn</span>}</span>
              </label>
            ))}
          </fieldset>
          <Pager page={page} pageSize={PAGE_SIZE} total={found.data?.total ?? 0} onPage={(n) => { setProductId(null); setPage(n) }} />
          {product && (
            <fieldset className="pick">
              <legend>2. Biện pháp</legend>
              <label className={action === 'HIDE_PRODUCT' ? 'on' : ''}><input type="radio" name="action" checked={action === 'HIDE_PRODUCT'} onChange={() => setAction('HIDE_PRODUCT')} /><span>Ẩn cả sản phẩm<span className="muted block">Khi mọi lô đều có thể bị lỗi, hoặc nhãn sai</span></span></label>
              <label className={action === 'LOCK_BATCH' ? 'on' : ''}><input type="radio" name="action" checked={action === 'LOCK_BATCH'} onChange={() => setAction('LOCK_BATCH')} /><span>Khóa một lô<span className="muted block">Khi chỉ một lô bị lỗi; các lô khác vẫn bán</span></span></label>
            </fieldset>
          )}
          {product && action === 'LOCK_BATCH' && (product.batches.length === 0 ? <p className="muted">Sản phẩm này chưa có lô hàng nào.</p> : (
            <fieldset className="pick">
              <legend>Lô hàng</legend>
              {product.batches.map((b) => {
                const why = lockClosed(b)
                return (
                  <label key={b.batch_id} className={why ? 'off' : batch === b ? 'on' : ''}>
                    <input type="radio" name="batch" disabled={!!why} checked={batch === b} onChange={() => setBatchId(b.batch_id)} />
                    <span>Lô {b.batch_code}{b.in_case && <b> · lô người mua đã nhận</b>}<span className="muted block">Hạn dùng {day(b.expiry_date)}, còn {b.quantity_on_hand} trong kho{why && ` · ${why}`}</span></span>
                  </label>
                )
              })}
            </fieldset>
          ))}
          {product && action && <ReasonField id="measure-reason" label="Lý do (bắt buộc, cửa hàng đọc được)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={MEASURE_REASONS} />}
          <WhyClosed id="measure-stop" reason={stop} />
          <button type="submit" className={`btn ${now ? 'btn-danger' : 'btn-primary'}`} disabled={send.isPending || !!stop} aria-describedby="measure-stop">{label}</button>
        </form>
      )}
      {asking && product && action && (
        <ConfirmDialog title={`${label}?`} action={label} danger={now} pending={send.isPending} stop={send.isPending ? null : stop} error={send.isError ? messageOf(send.error) : null} onConfirm={() => send.mutate()} onClose={() => setAsking(false)}>
          <p><b>{product.product_name}</b>{batch && ` · lô ${batch.batch_code}`}</p>
          {label === SEND_UP && <p>{SEND_UP_EFFECT} Nếu được áp dụng:</p>}
          <p>{applyEffect(action, batch?.batch_code ?? null, (batch ?? product).open_orders)}</p>
          <p className="user-text">Lý do: {reason.trim()}</p>
        </ConfirmDialog>
      )}
    </div>
  )
}
