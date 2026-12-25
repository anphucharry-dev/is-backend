// Package 3 of /admin, story of the task: Support confirms a complaint, locks a batch, then asks to hide the product; the
// Administrator applies it; the buyer no longer finds it; the Administrator lifts it. One width per part; the parts use
// different products and buyers, so they can run side by side:
//   node scripts/browser_checks/admin_measures.mjs 1440   |   ... 390      (see admin_lib.mjs)
import { readFileSync } from 'node:fs'
import { apiAs, audit, complaintAbout, EMAIL, finish, launch, must, ownBuyer, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const read = (file) => JSON.parse(readFileSync(new URL(`../../docs/demo-data/${file}`, import.meta.url), 'utf8'))
const catalog = read('demo_catalog.json')
// Two products of the same shop that a recipe on the blog uses: the only fixed keys here are the barcodes of the demo catalogue.
const item = catalog.products.find((x) => x.barcode === (width === 1440 ? '2000000000015' : '2000000000077'))
const recipe = read('blog_posts.json').find((b) => b.on_platform.some((i) => i.barcode === item.barcode))
const shop = catalog.sellers.find((s) => s.key === item.seller)
const tag = `measures${width}`
const WHY = `Lô hàng phồng nắp, có mùi lạ (${tag})`
const admin = await apiAs('staff', EMAIL.admin), support = await apiAs('staff', EMAIL.support), seller = await apiAs('seller', shop.email)
const search = async (q) => must(admin('GET', `/products/search?${q}`), 'search')
const live = async (productId) => {
  const all = [...(await must(admin('GET', '/staff/measures/board?tab=pending&page_size=50'), 'board')).items, ...(await must(admin('GET', '/staff/measures/board?tab=active&page_size=50'), 'board')).items]
  return all.filter((m) => m.product_id === productId)
}
const tidy = async (productId) => {
  for (const m of await live(productId)) await must(admin('POST', `/staff/measures/${m.measure_id}/${m.status === 'APPLIED' ? 'lift' : 'reject'}`, { reason: 'Dọn dữ liệu kiểm thử' }), 'tidy up')
}

// Data: a delivered order of this product, a complaint with a photo, and a second cart.
const id = (await must(seller('GET', '/sellers/me/products'), 'products')).find((x) => x.latest_version.product_name === item.product_name).product_id
await tidy(id)
if (item.batches.length < 2) {  // a second batch, so that locking one leaves the product on sale
  const extra = { batch_code: `QA-${tag}`, expiry_date: new Date(Date.now() + 400 * 864e5).toISOString().slice(0, 10), quantity_on_hand: 50 }
  const r = await seller('POST', `/sellers/me/products/${id}/batches`, extra)
  if (![201, 409].includes(r.status)) throw new Error(`second batch: ${r.status} ${JSON.stringify(r.body)}`)
}
const buyer = await ownBuyer(tag)
await buyer.cart(id)
const { complaint_id: cid } = await complaintAbout(buyer, seller, 'Nắp chai phồng lên, mở ra có mùi lạ')
await buyer.cart(id)
const single = await complaintAbout(buyer, seller, 'Chỉ một chai bị nứt khi giao')  // found right by Support, needs no measure
await must(support('POST', `/staff/complaints/${single.complaint_id}/claim`), 'claim')
await must(support('POST', `/staff/complaints/${single.complaint_id}/resolve`, { verification: 'CONFIRMED', resolution: 'Chai nứt khi giao hàng' }), 'conclude')
await buyer.cart(id)
await must(buyer.order(), 'an open order')  // so that the dialogs have something to count
await buyer.cart(id)

const browser = await launch()
const people = []
const enter = async (name, ...login) => { const u = await person(browser, name, width); people.push(u); await u.login(...login); return u }
try {
  const s = await enter('support')
  await s.open(`/admin/khieu-nai/${cid}`)
  s.check(!(await s.text()).includes('Đề xuất biện pháp'), 'no measure before the complaint is confirmed')
  await s.click('Nhận xử lý', 'main')
  await s.said('Bạn đã nhận vụ này.')
  await s.focusAt('#case-act', '"Nhận xử lý"')
  s.check((await s.text()).includes('Tệp 1 của người mua') && !(await s.text()).includes('Tệp #'), 'the evidence is "Tệp 1 của người mua"')
  await s.choose('Khiếu nại đúng', 'main')
  await s.fill('case-text', 'Đã xem ảnh, hàng hỏng thật', 'main')
  await s.click('Kết luận khiếu nại đúng', 'main form')
  await s.click('Kết luận khiếu nại đúng', 'dialog[open]')
  await s.said('Đã kết luận: khiếu nại đúng.')
  await s.focusAt('#case-act', 'the conclusion')
  await s.shot('case-confirmed')

  // Both complaints were found right and nobody has proposed a measure: a card on the start page, a tab, two answers.
  const TAB = '/admin/san-pham-vi-pham?muc=chua-co-bien-phap', TAB_NAME = 'Khiếu nại đúng, chưa có biện pháp'
  const open = async () => (await must(support('GET', '/staff/measures/waiting-complaints?page_size=50'), 'waiting complaints'))
  const code = (await must(support('GET', `/staff/complaints/${cid}`), 'complaint')).tracking_code
  const tabs = (u) => u.p.$$eval('main button[aria-pressed]', (x) => x.map((e) => ({ name: e.innerText.replace(/\s+/g, ' ').trim(), on: e.getAttribute('aria-pressed') === 'true' })))
  await s.open('/admin')
  s.check((await s.text()).includes(TAB_NAME), 'the start page has a card for them')
  await s.open('/admin/san-pham-vi-pham')
  await s.click(TAB_NAME, 'main')
  s.check((await s.at()) === TAB, `the tab has its own address (${await s.at()})`)
  await s.p.reload({ waitUntil: 'networkidle0' })
  const label = `${TAB_NAME} (${(await open()).total})`
  s.check((await tabs(s)).some((t) => t.name === label && t.on), `the tab is open after a refresh and counts them (${(await tabs(s)).map((t) => t.name).join(' | ')})`)
  let row = await s.card(single.tracking_code, 'main tbody tr')
  const says = await s.text(row)
  s.check([item.product_name, 'Chai nứt khi giao hàng', shop.shop_name].every((x) => says.includes(x)), 'the row names product, conclusion and shop')
  s.check(!(await s.text()).includes('Khách kiểm thử') && !(await s.text()).includes(buyer.email) && !/DAMAGED|CONFIRMED|RESOLVED/.test(await s.text()), 'no buyer and no code words in the list')
  for (const f of await audit(s.p)) s.fail(`waiting complaints: ${f}`)
  await s.shot('measures-waiting')
  await s.click('Không cần biện pháp', row)
  s.check((await s.text('dialog[open]')).includes(single.tracking_code), 'the dialog names the complaint')
  const shut = () => s.p.$eval('dialog[open] button[type=submit]', (b) => b.disabled)
  s.check(await shut(), 'closed without a reason')
  await s.fill('no-measure', 'ab', 'dialog[open]')
  s.check(await shut(), 'closed with two characters')
  await s.p.keyboard.press('Escape')
  s.check((await s.p.$('dialog[open]')) === null && (await open()).items.some((x) => x.complaint_id === single.complaint_id), 'Escape changes nothing')
  await s.click('Không cần biện pháp', row)
  await s.fill('no-measure', 'Lỗi do giao hàng, không do sản phẩm', 'dialog[open]')
  for (const f of await audit(s.p, 'dialog[open]')) s.fail(`dialog "Không cần biện pháp": ${f}`)
  await s.buttonsInSight('Không cần biện pháp')
  await s.shot('measure-none-dialog')
  const marked = await s.twice('Không cần biện pháp', 'dialog[open]')
  s.check(marked.length === 1 && marked[0] === `POST /staff/complaints/${single.complaint_id}/no-measure`, `"Không cần biện pháp" pressed twice sends one request (${marked.join(', ')})`)
  await s.said('Đã ghi: không cần biện pháp.')
  await s.focusAt('#measures', '"Không cần biện pháp"')
  s.check(!(await open()).items.some((x) => x.complaint_id === single.complaint_id) && !(await s.text()).includes(single.tracking_code), 'it is gone from the list')
  row = await s.card(code, 'main tbody tr')
  await s.click('Đề xuất biện pháp', row)
  s.check((await s.at()) === `/admin/san-pham-vi-pham/moi?khieu-nai=${cid}`, `the other one opens the new measure with its complaint (${await s.at()})`)
  await s.click('← Khiếu nại đúng, chưa có biện pháp', 'main')
  s.check((await s.at()) === TAB, `and leads back to the list (${await s.at()})`)

  // Lock the batch the buyer received, at once.
  const start = async () => {
    await s.open(`/admin/khieu-nai/${cid}`)
    await s.click('Đề xuất biện pháp', 'main')
    s.check((await s.at()) === `/admin/san-pham-vi-pham/moi?khieu-nai=${cid}`, `the case opens the new measure (${await s.at()})`)
    s.check((await s.text()).includes(item.product_name), 'the product complained about is offered')
  }
  const target = (await must(support('GET', `/staff/measures/targets?complaint_id=${cid}`), 'targets')).items[0]
  const batch = target.batches.find((b) => b.in_case)
  s.check(target.open_orders > 0 && batch.open_orders > 0, 'the open order is counted for the product and the batch')
  await start()
  await s.choose('Khóa một lô', 'main')
  const received = target.batches.filter((b) => b.in_case)
  const chosen = await s.p.$$eval('main input[name=batch]:checked', (x) => x.map((e) => e.closest('label').innerText))
  s.check(received.length === 1 && chosen.length === 1 && chosen[0].includes(batch.batch_code), `the one batch the buyer received is already chosen (${chosen})`)
  await s.fill('Lý do', WHY, 'main')
  for (const f of await audit(s.p)) s.fail(`new measure: ${f}`)
  await s.shot('measure-new-lock')
  await s.click('Khóa lô ngay', 'main')
  let dialog = await s.text('dialog[open]')
  s.check(dialog.includes(`Lô ${batch.batch_code} không bán được nữa`), 'the dialog names the batch')
  s.check(dialog.includes(`${batch.open_orders} đơn đã giữ hàng từ lô này không bị hủy`), `the dialog counts ${batch.open_orders} open orders of the batch`)
  await s.shot('measure-lock-dialog')
  await s.click('Khóa lô ngay', 'dialog[open]')
  await s.said('Đã áp dụng biện pháp.')
  await s.focusAt('#measure-title', '"Khóa lô ngay"')
  const lock = (await live(id)).find((m) => m.batch_id === batch.batch_id)
  s.check(lock?.status === 'APPLIED', 'the batch is locked at once')
  s.check(!(await open()).items.some((x) => x.complaint_id === cid), 'its complaint waits for a measure no longer')

  // Hiding the product is not Support's to decide.
  const lives = async (...names) => {
    await s.open(`/admin/khieu-nai/${cid}`)
    const links = await s.p.$$eval('main a[href^="/admin/san-pham-vi-pham/"]', (x) => x.map((e) => e.innerText.trim()).filter((t) => !t.startsWith('Đề xuất')))
    s.check(JSON.stringify(links) === JSON.stringify(names), `the case lists what already runs: ${links.join(' | ') || 'nothing'}`)
  }
  const lockName = `Khóa lô ${batch.batch_code}: ${item.product_name}`, hideName = `Ẩn cả sản phẩm: ${item.product_name}`
  await lives(lockName)
  s.check((await s.text()).includes('Đề xuất biện pháp khác'), 'and offers another measure, not the same again')
  await start()
  await s.choose('Ẩn cả sản phẩm', 'main')
  await s.fill('Lý do', WHY, 'main')
  s.check(!(await s.p.$$eval('button', (b) => b.some((e) => e.innerText.trim() === 'Ẩn sản phẩm ngay'))), 'no "Ẩn sản phẩm ngay" for Support')
  await s.shot('measure-new-hide')
  await s.click('Gửi quản trị viên quyết định', 'main')
  s.check((await s.text('dialog[open]')).includes(`${target.open_orders} đơn đang mở không bị hủy`), `the dialog counts ${target.open_orders} open orders of the product`)
  await s.click('Gửi quản trị viên quyết định', 'dialog[open]')
  await s.said('Đã gửi đề xuất, chờ quyết định.')
  await s.focusAt('#measure-title', '"Gửi quản trị viên quyết định"')
  const hide = (await live(id)).find((m) => m.action === 'HIDE_PRODUCT')
  s.check(hide?.status === 'ESCALATED' && (await search(`barcode=${item.barcode}`)).total === 1, 'the hide waits for the Administrator, the product is still sold')
  await s.open(`/admin/san-pham-vi-pham/${hide.measure_id}`)
  s.check(!(await s.p.$$eval('main button', (b) => b.some((e) => /Áp dụng biện pháp|Từ chối đề xuất/.test(e.innerText)))), 'Support cannot decide it')
  await s.click('← Về khiếu nại', 'main')
  s.check((await s.at()) === `/admin/khieu-nai/${cid}`, `the measure leads back to its case (${await s.at()})`)
  await lives(lockName, hideName)
  s.check(!(await s.text()).includes('Đề xuất biện pháp'), 'nothing wider can be proposed')

  // The Administrator reads the case and decides.
  const a = await enter('admin')
  await a.open('/admin/san-pham-vi-pham')
  a.check((await a.text()).includes('Chờ quyết định') && (await a.text()).includes(item.product_name), 'the proposal is in the first tab')
  a.check((await tabs(a)).length === 3 && !(await a.text()).includes(TAB_NAME), 'whoever may not propose has three tabs')
  a.requests.length = 0
  await a.open(TAB)
  a.check((await tabs(a))[0]?.on && !a.requests.some((r) => r.includes('waiting-complaints')), 'its typed address shows the first tab and asks for nothing')
  for (const f of await audit(a.p)) a.fail(`list: ${f}`)
  await a.shot('measures-list')
  await a.open(`/admin/san-pham-vi-pham/${hide.measure_id}`)
  const detail = await must(admin('GET', `/staff/measures/${hide.measure_id}/detail`), 'detail')
  const text = await a.text()
  a.check(text.includes(WHY) && text.includes('Nắp chai phồng lên') && text.includes(detail.case.tracking_code), 'reason, description and case are shown')
  a.check(text.includes('Tệp 1 của người mua') && !text.includes('Tệp #'), 'the evidence is "Tệp 1 của người mua" here too')
  a.check(!text.includes('Khách kiểm thử') && !text.includes(buyer.email) && !text.includes('0901234567'), 'the buyer is not named')
  a.check(!/ESCALATED|HIDE_PRODUCT|DAMAGED|CONFIRMED/.test(text), 'no code words on the page')
  for (const f of await audit(a.p)) a.fail(`detail: ${f}`)
  await a.shot('measure-escalated')
  await a.click('Áp dụng biện pháp', 'main')
  dialog = await a.text('dialog[open]')
  a.check(dialog.includes('Người mua không còn tìm thấy') && dialog.includes(`${detail.open_orders} đơn đang mở không bị hủy`), 'the dialog says what happens')
  for (const f of await audit(a.p, 'dialog[open]')) a.fail(`dialog: ${f}`)
  await a.shot('measure-apply-dialog')
  await a.p.keyboard.press('Escape')
  a.check((await a.p.$('dialog[open]')) === null && (await live(id)).find((m) => m.measure_id === hide.measure_id)?.status === 'ESCALATED', 'Escape changes nothing')
  await a.click('Áp dụng biện pháp', 'main')
  await a.buttonsInSight('Áp dụng biện pháp')
  await a.click('Áp dụng biện pháp', 'dialog[open]')
  await a.said('Đã áp dụng biện pháp.')
  await a.focusAt('#measure-decision', '"Áp dụng biện pháp"')
  a.check((await a.p.$('dialog[open]')) === null && (await a.p.$$eval('main button', (b) => b.some((e) => e.innerText.trim() === 'Gỡ biện pháp'))), 'applied; the next step is to lift it')
  const photo = async (when) => {
    await a.open(`/admin/san-pham-vi-pham/${hide.measure_id}`)
    a.check(await a.p.waitForFunction(() => { const i = document.querySelector('main .thumb img'); return i?.complete && i.naturalWidth > 0 }, { timeout: 5000 }).then(() => true, () => false), `the photo is shown ${when}`)
  }
  await photo('while the product is hidden')
  await a.shot('measure-applied')
  for (const u of [a, s]) {
    await u.open('/admin/san-pham-vi-pham?muc=dang-ap-dung')
    u.check(await u.photos(await u.card(hideName.split(': ')[1], 'main tbody tr')), 'the photo is in the list of measures while the product is hidden')
    await u.shot('measures-active')
  }
  await s.open(`/admin/san-pham-vi-pham/moi?khieu-nai=${cid}`)
  s.check((await s.text()).includes(item.product_name) && await s.photos('main'), 'and where a new measure is proposed')
  await s.shot('measure-new-hidden')
  await a.open(`/admin/san-pham-vi-pham/${hide.measure_id}`)

  // The buyer no longer finds it, anywhere.
  const b = await enter('buyer', 'buyer', buyer.email)
  const link = `main a[href="/san-pham/${id}"]`
  await b.open(`/tim-kiem?q=${encodeURIComponent(item.product_name)}`)
  b.check((await b.p.$(link)) === null, 'not in the search')
  await b.open('/')
  b.check((await b.p.$(link)) === null, 'not on the home page')
  await b.shot('home-hidden')
  b.expect([{ status: 404, path: `/products/${id}` }])
  await b.open(`/san-pham/${id}`)
  b.check(!(await b.text()).includes('Thêm vào giỏ'), 'its page sells nothing')
  b.expect([])
  const ingredient = async () => {
    await b.open(`/blog/${recipe.slug}`)
    await b.click('Mua nguyên liệu món này')
    return (await b.text('[role=dialog]')).includes(item.product_name) && (await b.p.$$eval(`a[href="/san-pham/${id}"]`, (x) => x.length > 0))
  }
  b.check(!(await ingredient()), 'not among the ingredients of a recipe')
  await b.shot('recipe-hidden')
  await b.open('/gio-hang')
  b.check((await b.text()).includes('Sản phẩm không còn bán'), 'the cart says it is no longer sold')
  await b.open(`/khieu-nai/${cid}`)
  b.check(/Tệp #\d+/.test(await b.text()) && !(await b.text()).includes('Tệp 1 của'), 'the buyer reads "Tệp #…" as before')
  const refused = await buyer.order()
  b.check(refused.status === 409 && refused.body.error.code === 'CART_HAS_UNAVAILABLE_ITEMS', 'the server refuses the order')
  const m = await enter('seller', 'seller', shop.email)
  await m.open('/ban-hang/bien-phap')
  m.check((await m.text()).includes(WHY), 'the shop sees the measure and its reason')
  await m.open('/ban-hang/khieu-nai')
  m.check(/Tệp #\d+/.test(await m.text()) && !/Tệp \d+ của/.test(await m.text()), 'the shop reads "Tệp #…" as before')

  // Lift both; the product is back.
  await a.click('Gỡ biện pháp', 'main')
  a.check((await a.text('dialog[open]')).includes('Sản phẩm bán lại được nếu'), 'the dialog says when it is sold again')
  await a.fill('Lý do', 'Cửa hàng đã thu hồi lô lỗi', 'dialog[open]')
  await a.click('Gỡ biện pháp', 'dialog[open]')
  await a.said('Đã gỡ biện pháp.')
  await a.focusAt('#measure-decision', '"Gỡ biện pháp"')
  a.check((await a.p.$('dialog[open]')) === null && (await a.text()).includes('Cửa hàng đã thu hồi lô lỗi'), 'lifted, with its reason')
  await a.shot('measure-lifted')
  await s.open(`/admin/san-pham-vi-pham/${lock.measure_id}`)
  await s.click('Gỡ biện pháp', 'main')
  await s.fill('Lý do', 'Lô đã được kiểm tra lại', 'dialog[open]')
  await s.click('Gỡ biện pháp', 'dialog[open]')
  s.check((await live(id)).length === 0, 'nothing is left in force')
  await lives()
  await b.open(`/tim-kiem?q=${encodeURIComponent(item.product_name)}`)
  b.check((await b.p.$(link)) !== null, 'the buyer finds it again')
  await b.open('/gio-hang')
  b.check(!(await b.text()).includes('Sản phẩm không còn bán'), 'the cart can be ordered again')
} catch (e) {
  if (!people.length) throw e
  people[0].failures.push(`stopped: ${e.stack}`)
} finally {
  await tidy(id).catch((e) => console.log(`could not tidy up: ${e.message}`))
  await browser.close()
}
finish(people)
