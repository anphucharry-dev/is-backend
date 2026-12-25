// Package 7 of /admin: the Administrator finds in the log who did something, reads it as a sentence, and opens the raw
// values. Read only; every part makes rows of its own, so the widths can run side by side:
//   node scripts/browser_checks/admin_audit.mjs 1440   |   ... 390      (see admin_lib.mjs)
import { apiAs, audit, EMAIL, finish, launch, must, ownBuyer, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const WHY = `Kiểm thử nhật ký ${width} ${String(Date.now()).slice(-6)}`
// Ours, not frozen in the plan: change them here if the page says it otherwise.
const FIELD = { person: 'Người', kind: 'Loại', from: 'Từ ngày', to: 'Đến ngày' }
const admin = await apiAs('staff', EMAIL.admin), support = await apiAs('staff', EMAIL.support), seller = await apiAs('seller', 'hatsen@demo.example.com')

// Data: Support proposes to hide a product and the Administrator refuses; a buyer writes an address.
const product = (await must(seller('GET', '/sellers/me/products'), 'products')).filter((x) => x.is_purchasable)[width === 1440 ? 2 : 3]
const { measure_id: id } = await must(support('POST', '/staff/measures', { action: 'HIDE_PRODUCT', product_id: product.product_id, reason: WHY }), 'a proposal')
await must(admin('POST', `/staff/measures/${id}/reject`, { reason: WHY }), 'refuse it')
const buyer = await ownBuyer(`audit${width}`)
const known = (await must(buyer.api('GET', '/buyers/me/addresses'), 'addresses'))[0]
await must(buyer.api('PATCH', `/buyers/me/addresses/${known.address_id}`, { recipient_name: 'Khách kiểm thử', phone: '0901234567', street: '5 Nguyễn Huệ', ward: 'Bến Nghé', province: 'TP. Hồ Chí Minh', is_default: true }), 'change the address')
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date())
const { full_name: supportName } = await must(support('GET', '/staff/me'), 'Support')

const browser = await launch()
const people = []
const enter = async (name) => { const u = await person(browser, name, width); people.push(u); await u.login(); return u }
const PRIVATE = /@|0901234567|Nguyễn Huệ|Khách kiểm thử|\$2b\$|"(password|token|phone|email|street)[a-z_]*":\s*"(?!\(đã ẩn\))/
const CODES = /\b[a-z]+_[a-z_]+\b|\b[A-Z]{3,}_[A-Z_]+\b|\b(null|true|false)\b/
try {
  const a = await enter('admin')
  await a.open('/admin/nhat-ky')
  const rows = 'main :is(li,tr):has(details), main :is(li,tr):has(button)'
  let text = await a.text()
  a.check(!PRIVATE.test(text), 'no private data in the newest rows')
  a.check(!/\b[A-Z]{3,}_[A-Z_]+\b/.test(text), 'sentences, no codes')
  a.check(text.includes('Người mua #'), 'a buyer is a number, not a name')
  for (const f of await audit(a.p)) a.fail(`log: ${f}`)
  await a.shot('audit')

  // Who, what kind, which day. The filters live in the address.
  await a.pick(FIELD.person, supportName)
  text = await a.text(await a.card(WHY, rows) ?? 'main')
  a.check(text.includes(supportName) && text.includes('đề xuất') && text.includes(product.latest_version.product_name), `one sentence: who did what to which product (${text.slice(0, 120).replace(/\s+/g, ' ')})`)
  const typed = [await a.typeDay(FIELD.from, today), await a.typeDay(FIELD.to, today)]
  a.check(typed.every((d) => d === today), `both days can be typed on the keyboard (${typed.map((d) => d || 'empty').join(', ')})`)
  await a.idle()
  const filtered = await a.at()
  a.check(filtered.includes(`tu=${today}`) && filtered.includes(`den=${today}`), `the filters are in the address (${filtered})`)
  await a.p.reload({ waitUntil: 'networkidle0' })
  a.check((await a.at()) === filtered && (await a.text()).includes(WHY), 'a refresh keeps the filters and the rows')
  const names = await a.p.$$eval(rows, (x) => x.map((e) => e.innerText))
  a.check(names.length > 0 && names.every((t) => t.includes(supportName)), `only rows of this person (${names.length})`)

  // The raw values open on demand.
  const card = await a.card(WHY, rows)
  const closed = await a.text(card)
  await a.click('Chi tiết', card)
  const opened = await a.text(card)
  a.check(opened.length > closed.length && !PRIVATE.test(opened), '"Chi tiết" opens the old and new values, without private data')
  a.check(!CODES.test(opened), `the details are words, no keys or codes (${opened.match(CODES)?.[0] ?? 'none'})`)
  await a.sideways('the log with details open')
  for (const f of await audit(a.p)) a.fail(`details: ${f}`)
  await a.shot('audit-details')

  // Every kind of change on the first pages, opened: still words.
  for (const page of [1, 2, 3]) {
    await a.open(`/admin/nhat-ky?trang=${page}`)
    const found = await a.p.$$eval('main details', (x, source) => x.flatMap((d) => { d.open = true; return d.innerText.match(new RegExp(source, 'g')) ?? [] }), CODES.source)
    a.check(!found.length, `page ${page}: no keys or codes in any details (${[...new Set(found)].slice(0, 6).join(', ') || 'none'})`)
  }

  // Paging and Back.
  await a.open('/admin/nhat-ky')
  const firstPage = await a.p.$$eval(rows, (x) => x.map((e) => e.innerText))
  await a.click('Trang sau', 'main')
  const secondPage = await a.p.$$eval(rows, (x) => x.map((e) => e.innerText))
  a.check((await a.at()).includes('trang=2') && secondPage.length > 0 && secondPage[0] !== firstPage[0], 'the second page is another one')
  await a.p.goBack({ waitUntil: 'networkidle0' })
  a.check(!(await a.at()).includes('trang=2'), 'Back returns to the first page')
  a.check(!a.requests.some((r) => /^(POST|PUT|PATCH|DELETE) \/staff/.test(r)), 'the page only reads')

  for (const name of ['moderator', 'support']) {
    const u = await enter(name)
    await u.open('/admin/nhat-ky')
    u.check((await u.text()).includes('Bạn không có quyền xem trang này') && !u.requests.some((r) => r.includes('/staff/audit-log')), 'refused, and nothing is asked for')
    await u.close()
  }
} catch (e) {
  if (!people.length) throw e
  people[0].failures.push(`stopped: ${e.stack}`)
} finally {
  await browser.close()
}
finish(people)
