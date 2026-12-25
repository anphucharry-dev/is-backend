// Package 4 of /admin, story of the task: Support decides a refund within the limit and passes a larger one on; a payout
// fails and is sent again; the Administrator decides the larger one and settles two payments that do not add up.
// One width per part, each with its own buyer and product, so they can run side by side:
//   node scripts/browser_checks/admin_money.mjs 1440   |   ... 390      (see admin_lib.mjs)
import { readFileSync } from 'node:fs'
import { apiAs, audit, cancelledAfterPaying, EMAIL, finish, launch, must, onlineOrder, ownBuyer, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const catalog = JSON.parse(readFileSync(new URL('../../docs/demo-data/demo_catalog.json', import.meta.url), 'utf8'))
const shop = catalog.sellers.find((s) => s.key === 'hatsen')
const NOTE = `Đã đối chiếu sao kê của cổng (${width})`
const money = (n) => n.toLocaleString('vi-VN')
const admin = await apiAs('staff', EMAIL.admin), support = await apiAs('staff', EMAIL.support), seller = await apiAs('seller', shop.email)
const limit = (await must(support('GET', '/staff/me'), 'Support')).refund_limit

// Data: two refunds of cancelled orders (one above the limit of Support) and two payments with a wrong amount.
const taken = new Set(['2000000000350', '2000000000381'].map((b) => catalog.products.find((x) => x.barcode === b).product_name))  // admin_review changes these
const onSale = (await must(seller('GET', '/sellers/me/products'), 'products'))
  .filter((x) => x.is_purchasable && !taken.has(x.latest_version.product_name) && x.available_quantity * x.current_price > limit + 100000)
const product = onSale[width === 1440 ? 0 : 1]
if (!product) throw new Error('no product with enough stock for a refund above the limit')
const buyer = await ownBuyer(`money${width}`)
const small = await cancelledAfterPaying(buyer, product.product_id, 1)
const big = await cancelledAfterPaying(buyer, product.product_id, Math.ceil((limit + 1) / product.current_price))
const arrived = await onlineOrder(buyer, product.product_id, 1, 'wrong amount')
const missing = await onlineOrder(buyer, product.product_id, 1, 'wrong amount')

const refundOf = async (o) => {
  for (const tab of ['todo', 'moving', 'done', 'failed']) for (let page = 1; ; page++) {
    const b = await must(admin('GET', `/staff/refunds/board?tab=${tab}&page_size=50&page=${page}`), 'refunds')
    const r = b.items.find((x) => x.shop_order_id === o.shop_order_id)
    if (r) return r
    if (page * 50 >= b.total) break
  }
  throw new Error(`no refund of shop order ${o.shop_order_id}`)
}

const browser = await launch()
const people = []
const enter = async (name) => { const u = await person(browser, name, width); people.push(u); await u.login(); return u }
/** Open the dialog from the card, read it, press its button twice at once: one request. */
const decide = async (u, label, scope, says, path, message) => {
  await u.click(label, scope)
  const dialog = await u.text('dialog[open]')
  for (const words of says) u.check(dialog.includes(words), `"${label}" says "${words}"`)
  for (const f of await audit(u.p, 'dialog[open]')) u.fail(`dialog "${label}": ${f}`)
  await u.shot(`money-${path.split('/').at(-1)}-dialog`)
  const sent = await u.twice(label, 'dialog[open]')
  u.check(sent.length === 1 && sent[0] === `POST ${path}`, `"${label}" pressed twice sends one request (${sent.join(', ')})`)
  u.check((await u.p.$('dialog[open]')) === null, `"${label}": the dialog is gone`)
  await u.said(message)
  await u.focusAt(`#refund-${path.split('/').at(-2)}, .admin-main h1`, `"${label}"`)
}
try {
  const s = await enter('support')
  await s.open('/admin/hoan-tien')
  const mine = await refundOf(small), large = await refundOf(big)
  s.check(mine.amount === small.amount && large.amount > limit, 'one refund within the limit and one above it')
  let card = await s.card(`đơn #${small.shop_order_id}`)
  s.check((await s.text(card)).includes('hủy') && (await s.text(card)).includes(money(small.amount)), 'the refund says in words why it exists, and how much')
  s.check((await s.text(card)).includes(product.latest_version.product_name), 'and which product was bought')
  s.check(!/UNDER_REVIEW|BUYER_CANCELLED|ESCALATED|APPROVED/.test(await s.text()), 'no code words on the page')
  s.check(!(await s.text()).includes('Khách kiểm thử') && !(await s.text()).includes(buyer.email), 'the buyer is not named')
  for (const f of await audit(s.p)) s.fail(`refunds: ${f}`)
  await s.shot('money-refunds')
  await decide(s, 'Duyệt hoàn tiền', card, [money(small.amount), 'Sau khi duyệt không rút lại được'], `/staff/refunds/${mine.refund_id}/approve`, 'Đã gửi lệnh chuyển tiền.')

  // The payout fails, is sent again, and arrives.
  await s.click('Đang chuyển', 'main')
  const tab = await s.at()
  await s.p.reload({ waitUntil: 'networkidle0' })
  s.check((await s.at()) === tab && tab !== '/admin/hoan-tien', 'the tab is in the address and stays after a refresh')
  card = await s.card(`đơn #${small.shop_order_id}`)
  s.check((await s.text(card)).toLowerCase().includes('mô phỏng'), 'the pretended result is labelled "Mô phỏng"')
  await s.click('Chuyển lỗi', card)
  await s.click('Lỗi', 'main')
  card = await s.card(`đơn #${small.shop_order_id}`)
  s.check((await s.text(card)).includes('Chuyển tiền lỗi, cần chuyển lại'), 'a payout that failed says that somebody must send it again')
  await decide(s, 'Chuyển tiền lại', card, ['Gửi lại lệnh chuyển', money(small.amount)], `/staff/refunds/${mine.refund_id}/retry`, 'Đã gửi lệnh chuyển tiền.')
  await s.click('Đang chuyển', 'main')
  card = await s.card(`đơn #${small.shop_order_id}`)
  await s.click('Chuyển thành công', card)
  await s.click('Xong', 'main')
  s.check((await s.card(`đơn #${small.shop_order_id}`)) !== null, 'the refund is under "Xong"')
  const done = await refundOf(small)
  s.check(done.status === 'COMPLETED' && done.payments.map((x) => x.result_status).join() === 'FAILED,SUCCESS', 'paid once, on the second try')
  await s.shot('money-done')

  // Above the limit it goes to the Administrator.
  await s.click('Cần quyết định', 'main')
  card = await s.card(`đơn #${big.shop_order_id}`)
  s.check(!(await s.text(card)).includes('Duyệt hoàn tiền'), 'no "Duyệt hoàn tiền" above the limit')
  await decide(s, 'Chuyển quản trị viên', card, ['vượt hạn mức của bạn', 'bạn không quyết định được nữa'], `/staff/refunds/${large.refund_id}/approve`, 'Đã chuyển quản trị viên quyết định.')
  card = await s.card(`đơn #${big.shop_order_id}`)
  s.check((await s.text(card)).includes('Đang chờ quản trị viên quyết định') && (await s.p.$$(`${card} button`)).length === 0, 'it waits for the Administrator, without a button')
  await s.shot('money-escalated')

  const a = await enter('admin')
  await a.open('/admin/hoan-tien')
  card = await a.card(`đơn #${big.shop_order_id}`)
  await decide(a, 'Duyệt hoàn tiền', card, [money(big.amount)], `/staff/refunds/${large.refund_id}/approve`, 'Đã gửi lệnh chuyển tiền.')
  await a.click('Đang chuyển', 'main')
  await a.click('Chuyển thành công', await a.card(`đơn #${big.shop_order_id}`))
  a.check((await refundOf(big)).status === 'COMPLETED', 'the larger refund is paid')

  // Two payments that do not add up.
  await a.open('/admin/hoan-tien?muc=doi-soat')
  card = await a.card(`Đơn hàng #${arrived.order_id}`)
  const words = await a.text(card)
  a.check(words.includes(money(arrived.charge.amount - 1000)) && words.includes(money(arrived.charge.amount)), 'both amounts are named')
  a.check(!(await a.text()).includes('Cổng báo đã nhận') && !/NEEDS_CHECK|AMOUNT_DIFFERS|ORDER_PAID/.test(await a.text()), 'no promise that the money came, no code words')
  for (const says of ['Đơn đang chờ đối soát không bị tự hủy và vẫn giữ hàng trong kho', 'Hạn trả tiền 30 phút tính theo lúc cổng trả lời, không theo lúc bạn chọn'])
    a.check((await a.text()).includes(says), `the page says: ${says}`)
  for (const f of await audit(a.p)) a.fail(`payments: ${f}`)
  await a.shot('money-payments')
  await a.click('Tiền đã về', card)
  a.check(await a.p.$eval('dialog[open] button[type=submit]', (b) => b.disabled), 'closed without a note')
  a.check((await a.text('dialog[open]')).includes(money(arrived.charge.amount)), 'the dialog says the full amount is recorded')
  await a.fill('Căn cứ', NOTE, 'dialog[open]')
  for (const f of await audit(a.p, 'dialog[open]')) a.fail(`dialog "Tiền đã về": ${f}`)
  await a.shot('money-arrived-dialog')
  let sent = await a.twice('Tiền đã về', 'dialog[open]')
  await a.said('Đã ghi kết quả: tiền đã về.')
  await a.focusAt('.admin-main h1', '"Tiền đã về"')
  a.check(sent.length === 1, `"Tiền đã về" pressed twice sends one request (${sent.join(', ')})`)
  const paid = await must(buyer.api('GET', `/buyers/me/orders/${arrived.order_id}`), 'the order')
  a.check(paid.payment_status === 'PAID' && paid.shop_orders[0].status === 'PLACED', 'the buyer sees a paid order')

  card = await a.card(`Đơn hàng #${missing.order_id}`)
  await a.click('Giao dịch không thành công', card)
  a.check((await a.text('dialog[open]')).includes('trả tiền lại được'), 'the dialog says the buyer can pay again')
  await a.fill('Căn cứ', NOTE, 'dialog[open]')
  await a.click('Giao dịch không thành công', 'dialog[open]')
  await a.said('Đã ghi kết quả: giao dịch không thành công.')
  a.check((await a.p.$('dialog[open]')) === null && !(await a.text()).includes(`Đơn hàng #${missing.order_id} `), 'settled, and gone from the list')
  const again = await buyer.api('POST', `/buyers/me/orders/${missing.order_id}/payments`)
  a.check(again.status === 201, `the buyer really can pay again (${again.status})`)

  // Somebody without the second permission sees one part only.
  const m = await enter('moderator')
  await m.open('/admin/hoan-tien?muc=doi-soat')
  m.check((await m.text('main h1')).trim() === 'Hoàn tiền' && !(await m.text()).includes('Đối soát'), `the title is "Hoàn tiền" only (${await m.text('main h1')})`)
  m.check(!(await m.text()).includes('Tiền đã về') && !m.requests.some((r) => r.includes('/staff/payments')), 'the Moderator has no "Đối soát" and asks for none')
} catch (e) {
  if (!people.length) throw e
  people[0].failures.push(`stopped: ${e.stack}`)
} finally {
  await browser.close()
}
finish(people)
