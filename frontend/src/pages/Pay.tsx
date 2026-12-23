import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ApiError, messageOf } from '../api/client'
import { useBuyerApi, useOrder } from '../api/buyer'
import type { PaymentOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'
import { PAY_CLOSED, payState } from '../lib/payView'

function useCountdown(targetIso?: string | null) {
  const targetMs = useMemo(() => {
    if (targetIso) {
      const parsed = Date.parse(targetIso)
      if (!Number.isNaN(parsed)) return parsed
    }
    return Date.now() + 30 * 60 * 1000
  }, [targetIso])

  const [remainingSec, setRemainingSec] = useState(() => Math.max(0, Math.floor((targetMs - Date.now()) / 1000)))

  useEffect(() => {
    const tick = () => setRemainingSec(Math.max(0, Math.floor((targetMs - Date.now()) / 1000)))
    tick()
    const timer = window.setInterval(tick, 1000)
    return () => window.clearInterval(timer)
  }, [targetMs])

  const mm = String(Math.floor(remainingSec / 60)).padStart(2, '0')
  const ss = String(remainingSec % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

function SimulatedQr({ seed, amount }: { seed: number; amount: number }) {
  // Deterministic 21x21 QR-like matrix with finder patterns so it looks crisp and authentic
  const cells = useMemo(() => {
    const size = 21
    const grid: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false))
    const drawFinder = (r0: number, c0: number) => {
      for (let r = 0; r < 7; r++) {
        for (let c = 0; c < 7; c++) {
          const isBorder = r === 0 || r === 6 || c === 0 || c === 6
          const isInner = r >= 2 && r <= 4 && c >= 2 && c <= 4
          grid[r0 + r][c0 + c] = isBorder || isInner
        }
      }
    }
    drawFinder(0, 0)
    drawFinder(0, size - 7)
    drawFinder(size - 7, 0)

    let h = (seed * 2654435761 + amount) >>> 0
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        const inFinder = (r < 8 && c < 8) || (r < 8 && c >= size - 8) || (r >= size - 8 && c < 8)
        if (inFinder) continue
        h = (h * 1664525 + 1013904223) >>> 0
        grid[r][c] = (h & 1) === 1
      }
    }
    return grid
  }, [seed, amount])

  return (
    <svg viewBox="0 0 21 21" className="pay-qr-svg" role="img" aria-label="Mã QR chuyển khoản">
      <rect width="21" height="21" fill="#ffffff" />
      {cells.map((row, r) =>
        row.map((on, c) => (on ? <rect key={`${r}-${c}`} x={c} y={r} width="1" height="1" fill="#111827" /> : null)),
      )}
    </svg>
  )
}

/** The simulated payment gateway: the buyer opens a charge, then "pays" or "fails" it on the demo endpoint. */
export function Pay() {
  const id = Number(useParams().orderId)
  const order = useOrder(id)
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const [txn, setTxn] = useState<PaymentOut | null>(null)
  const countdown = useCountdown(order.data?.pay_before)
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
  if (!order.data) return <Empty title="Không tìm thấy đơn hàng" />
  const o = order.data
  const navState = (location.state as { finalTotal?: number | null } | null) ?? null
  const displayTotal = navState?.finalTotal ?? o.grand_total ?? 0
  const live = txn ?? (o.payments ?? []).find((p) => p.result_status === 'PENDING') ?? null
  const demoOff = answer.error instanceof ApiError && answer.error.status === 404
  const state = payState(o, Date.now()) // the countdown re-renders this page every second, so the deadline closes it by itself
  if (state !== 'PAYABLE')
    return (
      <Empty title={PAY_CLOSED[state].title}>
        {PAY_CLOSED[state].text && <p>{PAY_CLOSED[state].text}</p>}
        <Link to={`/don-hang/${id}`}>Xem đơn hàng</Link>
      </Empty>
    )
  return (
    <div className="pay-wrap">
      {/* Thẻ 1: Xác nhận đặt hàng thành công */}
      <section className="pay-card" aria-label="Xác nhận đặt hàng">
        <div className="pay-check">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        </div>
        <h1 className="pay-title">ĐẶT HÀNG THÀNH CÔNG</h1>
        <p className="pay-order-code">Mã đơn #{o.order_id}</p>
        <div className="pay-facts">
          <div className="pay-fact-row">
            <span className="pay-fact-label">Thanh toán online:</span>
            <span className="pay-fact-val">{vnd(displayTotal)}</span>
          </div>
          {o.pay_before && (
            <div className="pay-fact-row">
              <span className="pay-fact-label">Hạn thanh toán:</span>
              <span className="pay-fact-val">{when(o.pay_before)}</span>
            </div>
          )}
        </div>
      </section>

      {/* Thẻ 2: Khối chuyển khoản QR */}
      <section className="pay-card" aria-label="Chuyển khoản QR">
        <p className="pay-qr-title">
          Chuyển khoản trước cho đơn này trong <span className="pay-countdown">{countdown}</span>
        </p>

        <div className="pay-qr-box">
          <SimulatedQr seed={o.order_id} amount={displayTotal} />
          <p className="pay-qr-once">QR CHỈ QUÉT ĐƯỢC 1 LẦN</p>
          <p className="pay-qr-amount">{vnd(displayTotal)}</p>
        </div>

        <p className="pay-qr-caption">Quét mã QR</p>

        {/* Điều khiển mô phỏng cổng thanh toán (Demo) */}
        <div className="pay-demo-box">
          {!live && (
            <>
              {open.isError && (
                <p className="err" role="alert">
                  {messageOf(open.error)}
                </p>
              )}
              <button type="button" className="btn btn-ghost" onClick={() => open.mutate()} disabled={open.isPending}>
                {open.isPending ? 'Đang tạo giao dịch…' : 'Mô phỏng thanh toán trên cổng demo'}
              </button>
            </>
          )}
          {live && (
            <>
              <p className="muted" style={{ margin: 0 }}>
                Giao dịch #{live.txn_id} đang chờ kết quả mô phỏng:
              </p>
              {answer.isError && (
                <p className="err" role="alert">
                  {demoOff ? 'Máy chủ chưa bật chế độ DEMO_MODE nên không mô phỏng được cổng thanh toán.' : messageOf(answer.error)}
                </p>
              )}
              <div className="actions" style={{ marginTop: 4 }}>
                <button type="button" className="btn btn-primary" onClick={() => answer.mutate({ txnId: live.txn_id, result: 'SUCCESS' })} disabled={answer.isPending}>
                  Thanh toán thành công
                </button>
                <button type="button" className="btn btn-ghost" onClick={() => answer.mutate({ txnId: live.txn_id, result: 'FAILED' })} disabled={answer.isPending}>
                  Thanh toán thất bại
                </button>
              </div>
            </>
          )}
        </div>
      </section>

      {/* Thanh hành động bên dưới */}
      <div className="pay-bottom-bar">
        <Link to="/" className="pay-home-btn">
          Trang chủ
        </Link>
        <Link to={`/don-hang/${id}`} className="pay-detail-btn">
          Xem chi tiết đơn hàng
        </Link>
      </div>
    </div>
  )
}
