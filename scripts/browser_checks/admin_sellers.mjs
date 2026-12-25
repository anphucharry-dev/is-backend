// Package 2 of /admin, story of the task: the Administrator suspends a shop, its products disappear and the shop reads why;
// restoring is refused while a paper is missing, then works. One width per part; the two parts use different shops, so they
// can run side by side:   node scripts/browser_checks/admin_sellers.mjs 1440   |   ... 390      (see admin_lib.mjs)
import { readFileSync } from 'node:fs'
import { apiAs, audit, EMAIL, finish, launch, must, ownBuyer, pdf, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const catalog = JSON.parse(readFileSync(new URL('../../docs/demo-data/demo_catalog.json', import.meta.url), 'utf8'))
const shop = catalog.sellers.find((s) => s.key === (width === 1440 ? 'thientam' : 'coba'))
const tag = `sellers${width}`
const REASON = `Bán hàng khi giấy tờ không còn hiệu lực (${tag})`
const admin = await apiAs('staff', EMAIL.admin), moderator = await apiAs('staff', EMAIL.moderator), seller = await apiAs('seller', shop.email)
const { seller_id: id } = await must(seller('GET', '/sellers/me'), 'the shop')
const page = `/admin/nguoi-ban/${id}`
const rights = () => must(admin('GET', `/staff/sellers/${id}`), 'the shop for staff')
if ((await rights()).selling_status !== 'ACTIVE') await must(admin('POST', `/staff/sellers/${id}/restore`, { reason: 'Chuẩn bị kiểm thử' }), 'restore a shop left suspended by an earlier run')

// Data: one open order and a second cart of this shop.
const product = (await must(seller('GET', '/sellers/me/products'), 'products')).find((x) => x.is_purchasable && x.available_quantity >= 3)
const buyer = await ownBuyer(tag)
await buyer.cart(product.product_id)
const open = (await must(buyer.order(), 'an open order')).shop_orders[0].shop_order_id
await buyer.cart(product.product_id)
const before = await rights()
const barcode = (await must(admin('GET', `/products/${product.product_id}`), 'the product')).barcode
const found = async () => (await must(admin('GET', `/products/search?barcode=${barcode}`), 'search')).total

const browser = await launch()
const people = []
const enter = async (name, ...login) => { const u = await person(browser, name, width); people.push(u); await u.login(...login); return u }
let paper = null
try {
  const a = await enter('admin')
  const { p, check } = a
  await a.open('/admin/nguoi-ban')
  await a.fill('Tìm theo tên', shop.email, 'main')
  await p.keyboard.press('Enter')
  await p.waitForFunction(() => location.search.includes('tim='), { timeout: 5000 }).catch(() => a.fail('the search is not in the address'))
  await a.idle()
  check((await a.text()).includes(shop.shop_name), 'the shop is found by its email')
  await a.shot('sellers-list')
  await a.click(shop.shop_name, 'main')
  check((await a.at()).startsWith(page), `the row opens ${page} (${await a.at()})`)
  await p.goBack({ waitUntil: 'networkidle0' })
  check((await a.at()).includes('tim='), 'Back keeps the search')

  // A status is told by words, colour and sign; only a shop that sells is green.
  const mark = async (words) => {
    const m = await p.$$eval('main .status', (x, w) => x.filter((e) => e.innerText.includes(w)).map((e) => ({ icon: !!e.querySelector('svg'), colour: getComputedStyle(e).backgroundColor }))[0], words)
    const [r, g, b] = (m?.colour.match(/\d+/g) ?? []).map(Number)
    return { ...m, green: g > r && g > b }
  }
  await a.open(page)
  const selling = await mark('Đang bán')
  check(selling.icon && selling.green, `"Đang bán" has a sign and is green (${JSON.stringify(selling)})`)
  const text = await a.text()
  check(text.includes('Đang bán') && text.includes(shop.email), 'status in words and the email')
  check(before.categories.every((c) => text.includes(c)), 'the granted categories')
  check(!/ACTIVE|SUSPEND|HOUSEHOLD|ENTERPRISE/.test(text), 'no code words on the page')
  for (const f of await audit(p)) a.fail(`${page}: ${f}`)
  await a.shot('seller-active')

  // The dialog says what happens, closes with Escape and gives the focus back.
  await a.click('Đình chỉ cửa hàng', 'main')
  let dialog = await a.text('dialog[open]')
  check(dialog.includes(`${before.products_on_sale} sản phẩm sẽ không còn hiện`), `the dialog counts ${before.products_on_sale} products`)
  check(dialog.includes(`${before.open_orders} đơn đang mở không bị hủy`), `the dialog counts ${before.open_orders} open orders`)
  check(await p.$eval('dialog[open] button[type=submit]', (b) => b.disabled), 'closed without a reason')
  for (const f of await audit(p, 'dialog[open]')) a.fail(`dialog: ${f}`)
  await a.shot('seller-suspend')
  await p.keyboard.press('Escape')
  check((await p.$('dialog[open]')) === null && (await p.evaluate(() => document.activeElement.innerText.trim())) === 'Đình chỉ cửa hàng', 'Escape closes, the focus goes back')
  check((await rights()).selling_status === 'ACTIVE', 'Escape changes nothing')
  await a.click('Đình chỉ cửa hàng', 'main')
  await a.fill('Lý do', REASON, 'dialog[open]')
  await a.buttonsInSight('Đình chỉ cửa hàng')
  await a.click('Đình chỉ cửa hàng', 'dialog[open]')
  await a.said('Đã đình chỉ cửa hàng.')
  await a.focusAt('#rights-status', '"Đình chỉ cửa hàng"')
  check((await p.$('dialog[open]')) === null && (await a.text()).includes('Bị đình chỉ'), 'suspended, and the page says so')
  check((await a.text()).includes(REASON), 'the decision is in the history')
  const stopped = await mark('Bị đình chỉ')
  check(stopped.icon && !stopped.green && stopped.colour !== selling.colour, `"Bị đình chỉ" has a sign and is not green (${JSON.stringify(stopped)})`)
  await a.shot('seller-suspended')

  // Buyers and the shop.
  check((await found()) === 0, 'the product left the search')
  const b = await enter('buyer', 'buyer', buyer.email)
  await b.open('/gio-hang')
  check((await b.text()).includes('Sản phẩm không còn bán') && (await b.p.$$eval('button', (x) => x.find((e) => e.innerText.includes('Tiến hành đặt hàng'))?.disabled)), 'the cart cannot be ordered')
  const refused = await buyer.order()
  check(refused.status === 409 && refused.body.error.code === 'CART_HAS_UNAVAILABLE_ITEMS', 'the server refuses the order as well')
  b.expect([{ status: 404, path: `/products/${product.product_id}` }])
  await b.open(`/san-pham/${product.product_id}`)
  check(!(await b.text()).includes('Thêm vào giỏ'), 'the product page sells nothing')
  const s = await enter('seller', 'seller', shop.email)
  await s.open('/ban-hang')
  check((await s.text()).includes(REASON), 'the shop reads the reason')
  await s.shot('shop-suspended')
  check((await seller('POST', `/sellers/me/shop-orders/${open}/accept`)).status === 200, 'the shop still accepts its open order')
  const m = await enter('moderator')
  await m.open(page)
  check(!(await m.p.$$eval('main button', (x) => x.some((e) => e.innerText.includes('Đình chỉ')))), 'the Moderator sees no "Đình chỉ"')
  await m.close()

  // Restoring: a paper becomes mandatory while the dialog is open; then the page itself says it; then the paper arrives.
  await a.open(page)
  await a.click('Khôi phục cửa hàng', 'main')
  await a.fill('Lý do', 'Cửa hàng đã khắc phục', 'dialog[open]')
  paper = await must(admin('POST', '/staff/criteria/document-types', { type_name: `Cam kết ${tag} ${Date.now()}`, applies_to: 'SELLER', seller_requirement: shop.business_type, has_expiry: false, reason: 'Kiểm thử' }), 'a new mandatory paper')
  a.expect([{ status: 409, path: `/staff/sellers/${id}/restore` }])
  await a.click('Khôi phục cửa hàng', 'dialog[open]')
  a.expect([])
  check((await rights()).selling_status === 'SUSPENDED', 'refused while a paper is missing')
  check(await p.$$eval('dialog[open] textarea', (t) => t[0]?.value === 'Cửa hàng đã khắc phục'), 'the typed reason is kept')
  await a.shot('seller-restore-refused')
  await a.open(page)
  check((await a.text()).includes(paper.type_name), 'the missing paper is named')
  check(await p.$$eval('main button', (x) => x.find((e) => e.innerText.trim() === 'Khôi phục cửa hàng')?.disabled === true), '"Khôi phục cửa hàng" is closed')
  await a.shot('seller-paper-missing')

  const form = new FormData()
  const cats = Object.fromEntries((await must(admin('GET', '/categories'), 'categories')).map((c) => [c.category_name, c.category_id]))
  form.set('data', JSON.stringify({
    application: { legal_name: shop.legal_name, tax_code: shop.tax_code, business_type: shop.business_type, business_address: shop.address, representative_name: shop.representative_name,
      representative_id_no: shop.representative_id_no, attp_exempt_basis: shop.attp_exempt_basis, category_ids: shop.scopes.map((n) => cats[n]) },
    documents: [{ doc_type_id: paper.doc_type_id, document_no: 'QA-1', issuer: 'UBND', issue_date: '2026-01-05', expiry_date: null, review_due_date: null, file_index: 0 }],
  }))
  form.append('files', pdf('cam-ket.pdf'))
  await must(seller('POST', '/sellers/me/applications', form), 'the shop sends the paper')
  const sent = (await rights()).documents.find((d) => d.doc_type_id === paper.doc_type_id)
  await must(moderator('POST', `/staff/documents/${sent.document_id}/check`, { result: 'VALID', verify_source: 'Kiểm thử' }), 'the Moderator checks it')
  await a.open(page)
  await a.click('Khôi phục cửa hàng', 'main')
  await a.fill('Lý do', 'Đã nhận đủ giấy tờ', 'dialog[open]')
  await a.click('Khôi phục cửa hàng', 'dialog[open]')
  await a.said('Đã khôi phục cửa hàng.')
  await a.focusAt('#rights-status', '"Khôi phục cửa hàng"')
  check((await p.$('dialog[open]')) === null && (await a.text()).includes('Đang bán'), 'restored')
  check((await found()) === 1, 'the product is found again')
  await s.open('/ban-hang')
  check(!(await s.text()).includes(REASON), 'the shop no longer reads the old reason')
  check((await rights()).products_on_sale === before.products_on_sale, 'as many products on sale as before')
} catch (e) {
  (people[0] ?? { failures: [] }).failures.push(`stopped: ${e.stack}`)
  if (!people.length) throw e
} finally {  // leave the stack as it was, whatever happened above
  if (paper) await admin('PUT', `/staff/criteria/document-types/${paper.doc_type_id}`, { type_name: paper.type_name, seller_requirement: 'NONE', has_expiry: false, reason: 'Kết thúc kiểm thử', expected_updated_at: paper.updated_at })
  if ((await rights()).selling_status !== 'ACTIVE') await admin('POST', `/staff/sellers/${id}/restore`, { reason: 'Kết thúc kiểm thử' })
  await browser.close()
}
finish(people)
