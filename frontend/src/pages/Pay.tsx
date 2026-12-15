import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, messageOf } from '../api/client'
import { useBuyerApi, useOrder } from '../api/buyer'
import type { PaymentOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'

/** The simulated payment gateway: the buyer opens a charge, then "pays" or "fails" it on the demo endpoint. */
export function Pay() {
  const id = Number(useParams().orderId)
  const order = useOrder(id)
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const [txn, setTxn] = useState<PaymentOut | null>(null)
  const open = useMutation({
    mutationFn: () => call<PaymentOut>(`/buyers/me/orders/${id}/payments`, { method: 'POST' }),
    onSuccess: setTxn,
  })
  const answer = useMutation({
    mutationFn: ({ txnId, result }: { txnId: number; result: 'SUCCESS' | 'FAILED' }) => call<PaymentOut>(`/demo/payments/${txnId}/result`, { method: 'POST', json: { result } }),
    onSuccess: (done) => {
      queries.invalidateQueries({ queryKey: ['order', id] })
      queries.invalidateQueries({ queryKey: ['orders'] })
      if (done.result_status === 'SUCCESS') {
        toast('Thanh toán thành công.')
        navigate(`/don-hang/${id}`, { replace: true })
      } else {
        setTxn(null)
        toast('Thanh toán không thành công. Bạn có thể thử lại.', 'error')
      }
    },
  })
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy đơn hàng" />
  if (order.isLoading) return <Loading />
  if (order.isError) return <ErrorState error={order.error} retry={() => order.refetch()} />
  const o = order.data!
  const live = txn ?? o.payments.find((p) => p.result_status === 'PENDING') ?? null
  const demoOff = answer.error instanceof ApiError && answer.error.status === 404
  if (o.payment_method !== 'ONLINE' || o.payment_status === 'PAID')
    return (
      <Empty title={o.payment_status === 'PAID' ? 'Đơn này đã thanh toán' : 'Đơn này thanh toán khi nhận hàng'}>
        <Link to={`/don-hang/${id}`}>Xem đơn hàng</Link>
      </Empty>
    )
  return (
    <div className="wrap narrow">
      <h1>Thanh toán đơn #{o.order_id}</h1>
      <section className="panel gateway" aria-label="Cổng thanh toán mô phỏng">
        <p className="muted">Cổng thanh toán mô phỏng: không có tiền thật được chuyển.</p>
        <p className="total-line">
          Số tiền <b className="price">{vnd(o.grand_total)}</b>
        </p>
        {o.pay_before && <p>Thanh toán trước {when(o.pay_before)}, quá hạn đơn sẽ tự hủy.</p>}
        {!live && (
          <>
            {open.isError && (
              <p className="err" role="alert">
                {messageOf(open.error)}
              </p>
            )}
            <button type="button" className="btn btn-primary" onClick={() => open.mutate()} disabled={open.isPending}>
              {open.isPending ? 'Đang tạo giao dịch…' : 'Mở cổng thanh toán'}
            </button>
          </>
        )}
        {live && (
          <>
            <p>
              Giao dịch #{live.txn_id} đang chờ kết quả. Chọn kết quả để mô phỏng bước thanh toán trên cổng.
            </p>
            {answer.isError && (
              <p className="err" role="alert">
                {demoOff ? 'Máy chủ chưa bật chế độ DEMO_MODE nên không mô phỏng được cổng thanh toán.' : messageOf(answer.error)}
              </p>
            )}
            <div className="actions">
              <button type="button" className="btn btn-primary" onClick={() => answer.mutate({ txnId: live.txn_id, result: 'SUCCESS' })} disabled={answer.isPending}>
                Thanh toán thành công
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => answer.mutate({ txnId: live.txn_id, result: 'FAILED' })} disabled={answer.isPending}>
                Thanh toán thất bại
              </button>
            </div>
          </>
        )}
      </section>
      <p>
        <Link to={`/don-hang/${id}`}>Để sau, xem đơn hàng</Link>
      </p>
    </div>
  )
}
