// Packages 0 and 1 of /admin: the menu, the no-permission page, Tổng quan and keyboard use, as one role at one or more widths.
//   node scripts/browser_checks/admin_overview.mjs <moderator|support|admin> [1440 1024 390]      (see admin_lib.mjs)
// QA_PACKAGE=1 leaves out the pages of packages that are not built yet (default: every page must be there).
import { apiAs, audit, EMAIL, finish, launch, person, tabOrder } from './admin_lib.mjs'

const role = process.argv[2]
const widths = process.argv.length > 3 ? process.argv.slice(3).map(Number) : [1440, 1024, 390]
const api = await apiAs('staff', EMAIL[role])
const me = (await api('GET', '/staff/me')).body
const badges = (await api('GET', '/staff/badges')).body
const { queues } = (await api('GET', '/staff/work-queues')).body
const can = (...codes) => codes.some((c) => me.permissions.includes(c))
// docs/qa/ADMIN_PLAN.md "Pages, routes, permissions"
const PAGES = [
  ['Tổng quan', 'Tổng quan', '/admin', can('WORKQUEUE_VIEW', 'REPORT_VIEW'), 1],
  ['Xét duyệt', 'Hồ sơ người bán', '/admin/ho-so-nguoi-ban', can('SELLER_REVIEW'), 1],
  ['Xét duyệt', 'Phiên bản sản phẩm', '/admin/phien-ban-san-pham', can('PRODUCT_REVIEW'), 1],
  ['Xử lý', 'Khiếu nại', '/admin/khieu-nai', can('COMPLAINT_HANDLE', 'REFUND_APPROVE'), 1],
  ['Xử lý', 'Sản phẩm vi phạm', '/admin/san-pham-vi-pham', can('MEASURE_PROPOSE', 'MEASURE_DECIDE'), 3],
  ['Xử lý', !can('PAYMENT_RECONCILE') ? 'Hoàn tiền' : can('REFUND_APPROVE') ? 'Hoàn tiền & đối soát' : 'Đối soát', '/admin/hoan-tien', can('REFUND_APPROVE', 'PAYMENT_RECONCILE'), 4],
  ['Quản lý', 'Người bán', '/admin/nguoi-ban', can('SELLER_SUSPEND', 'SELLER_RESTORE'), 2],
  ['Quản lý', 'Phân quyền', '/admin/phan-quyen', can('PERMISSION_MANAGE'), 5],
  ['Quản lý', 'Tiêu chí duyệt', '/admin/tieu-chi', can('CRITERIA_MANAGE'), 6],
  ['Quản lý', 'Nhật ký', '/admin/nhat-ky', can('AUDIT_VIEW'), 7],
].filter((x) => x[4] <= Number(process.env.QA_PACKAGE ?? 7))
const NAV = 'nav[aria-label="Khu quản trị"]'
const DENIED = 'Bạn không có quyền xem trang này'
const MISSING = 'Không tìm thấy trang'
const browser = await launch()

async function run(width) {
  const u = await person(browser, role, width)
  const { p, check } = u
  await u.login()
  check((await u.at()) === '/admin', `after login: Tổng quan (${await u.at()})`)
  await u.sideways('/admin')

  // Menu: the pages of this person, in order, nothing else. (Pages of later packages may be missing until they are built.)
  if (width < 1024) {
    const state = () => p.$$eval('button[aria-expanded]', (b) => b.find((x) => x.innerText.trim().startsWith('Menu'))?.getAttribute('aria-expanded'))
    check((await state()) === 'false', 'one closed "Menu" button')
    check(await p.$eval('.admin-bar button[aria-expanded]', (b) => b.innerText.trim() === 'Menu' && b.getClientRects().length > 0).catch(() => false), 'the "Menu" button is in the dark bar')
    await u.click('Menu')
    check((await state()) === 'true', 'the button opens the menu')
    await u.shot('menu')
  }
  const links = await p.$$eval(`${NAV} a`, (l) => l.filter((a) => a.getClientRects().length).map((a) => ({ href: a.getAttribute('href').split('?')[0], text: a.innerText.replace(/\s+/g, ' ').trim(), icon: !!a.querySelector('svg') })))
  const mine = PAGES.filter((x) => x[3])
  for (const [, label, path] of mine) check(links.some((l) => l.href === path && l.text.replace(/\s*\d.*$/, '') === label), `menu has "${label}"`)
  check(links.every((l) => mine.some((x) => x[2] === l.href)), `menu has nothing else (${links.map((l) => l.text).join(' | ')})`)
  check(links.every((l) => l.icon), 'every menu item has an icon')
  const nav = await u.text(NAV)
  for (const g of ['Tổng quan', 'Xét duyệt', 'Xử lý', 'Quản lý'])
    if (g !== 'Tổng quan') check(nav.toLowerCase().includes(g.toLowerCase()) === mine.some((x) => x[0] === g), `group "${g}" is ${mine.some((x) => x[0] === g) ? 'shown' : 'hidden'}`)
  const count = (path) => Number(links.find((l) => l.href === path)?.text.match(/(\d+)\D*$/)?.[1] ?? 0)
  for (const [path, n] of [['/admin/ho-so-nguoi-ban', badges.applications], ['/admin/phien-ban-san-pham', badges.product_versions], ['/admin/khieu-nai', badges.complaints]])
    if (n !== null) check(count(path) === n, `badge of ${path}: ${count(path)} = ${n}`)

  // Tổng quan
  if (width < 1024) { await p.keyboard.press('Escape'); await u.open('/admin') }
  const body = await u.text()
  check(body.includes('Việc cần làm'), 'heading "Việc cần làm"')
  const todo = queues.filter((q) => q.todo_count)
  if (!todo.length) check(body.includes('Hiện không có việc nào đang chờ bạn.'), 'one friendly line when nothing waits')
  for (const i of todo.flatMap((q) => q.items.slice(0, 1))) check(body.includes(i.title), `card of "${i.title}"`)
  const uncovered = queues.find((q) => q.queue === 'complaints_without_measure')
  check(!!uncovered === can('MEASURE_PROPOSE'), 'complaints without a measure are work for whoever may propose one, and for nobody else')
  check(body.includes('Khiếu nại đúng, chưa có biện pháp') === !!uncovered?.todo_count, `their card is ${uncovered?.todo_count ? 'shown' : 'not shown'}`)
  check(!/\b(null|undefined|NaN|[A-Z]{3,}_[A-Z_]{2,})\b/.test(body), 'no code or empty value in the text')
  for (const h of ['Báo cáo toàn sàn', 'Từng cửa hàng']) check(body.includes(h) === can('REPORT_VIEW'), `"${h}" ${can('REPORT_VIEW') ? 'shown' : 'hidden'}`)
  if (can('REPORT_VIEW')) {
    for (const label of ['Hôm nay', '7 ngày', '30 ngày', 'Tháng này', 'Tùy chọn']) if (await u.click(label, 'main')) await u.sideways(label)
    await u.click('30 ngày', 'main')
    const report = await u.text()
    for (const label of ['Đơn đặt', 'Giá trị hàng bán', 'Đơn hủy', 'Đã hoàn tiền', 'Chờ thanh toán', 'Cách tính']) check(report.includes(label), `report says "${label}"`)
    check(!/lợi nhuận/i.test(report), 'no profit figure')
    // Five figures: none stands alone at the end of a wide or two-column page.
    const rows = await p.$$eval('main .stat-grid .stat', (all) => {
      const tops = {}
      for (const e of all) { const r = e.getBoundingClientRect(), k = Math.round(r.top); (tops[k] ??= []).push(r.width) }
      const g = all[0].parentElement.getBoundingClientRect().width
      return { counts: Object.keys(tops).map(Number).sort((a, b) => a - b).map((k) => tops[k].length), full: Object.values(tops).every((w) => Math.abs(w.reduce((a, b) => a + b, 0) + 12 * (w.length - 1) - g) < 8) }
    })
    const wanted = { 1440: ['3,2'], 1024: ['3,2', '1,2,2'], 390: ['1,1,1,1,1'] }[width]
    if (wanted) check(wanted.includes(rows.counts.join()) && rows.full, `the five figures stand ${rows.counts.join(' + ')} and fill every row`)
    check(/không cộng vào giá trị hàng bán/i.test(report), 'pending payment is said to be apart')
    const chart = await p.evaluate(() => ({ svg: document.querySelectorAll('main svg rect').length > 0, table: document.querySelectorAll('main table').length }))
    check(chart.svg && chart.table >= 1, `chart with a table for screen readers (${JSON.stringify(chart)})`)
    // Sort with the keyboard; a period typed the wrong way round is explained at the field and asks the server for nothing.
    if (width >= 1024) {
      const head = () => p.$eval('main th[aria-sort]', (e) => `${e.innerText.trim()} ${e.getAttribute('aria-sort')}`)
      const first = await head()
      await p.evaluate(() => [...document.querySelectorAll('main th button')].find((b) => b.innerText.includes('Giao đúng hẹn')).focus())
      await p.keyboard.press('Enter'); await u.idle()
      check((await head()).startsWith('Giao đúng hẹn'), `Enter sorts the shop table (${first} -> ${await head()})`)
    }
    u.requests.length = 0
    const good = await u.at()
    await u.open('/admin?tu=2026-12-20&den=2026-12-01')
    check(await p.$eval('main [role=alert]', (e) => e.innerText.trim().length > 10).catch(() => false), 'a period that ends before it starts is explained')
    check(!u.requests.some((r) => r.includes('/reports/')), 'and is not sent to the server')
    await u.shot('ky-sai')
    await p.goBack({ waitUntil: 'networkidle0' })
    check((await u.at()) === good, 'Back returns to the period and the sorting before')
    const before = await u.at()
    await p.reload({ waitUntil: 'networkidle0' })
    check((await u.at()) === before, `the period stays in the address after a refresh (${before})`)
    const shops = (await api('GET', `/staff/reports/sellers?from=${new Date(Date.now() - 29 * 864e5).toISOString().slice(0, 10)}&to=${new Date().toISOString().slice(0, 10)}`)).body
    if (shops.some((s) => !s.delivered_with_promise)) check((await u.text()).includes('Chưa có dữ liệu'), 'a shop without deliveries says "Chưa có dữ liệu"')
    for (const s of shops.filter((x) => x.delivered_with_promise)) check((await u.text()).includes(`${s.delivered_on_time}/${s.delivered_with_promise} đơn (${Math.round(s.on_time_rate * 100)}%)`), `on-time words of ${s.shop_name}`)
    await u.open('/admin?tu=2026-12-01&den=2026-12-20')
    const typed = await u.typeDay('Từ ngày', '2026-11-15')
    check(typed === '2026-11-15', `a day can be typed on the keyboard (the box holds ${typed || 'nothing'})`)
    await u.open('/admin')
  }
  for (const a of await audit(p)) u.fail(`Tổng quan: ${a}`)
  for (const a of await audit(p, NAV)) u.fail(`menu: ${a}`)
  await u.shot('tong-quan')

  // A card opens its case.
  if (todo.length) {
    const title = todo[0].items[0].title
    if (await u.click(title, 'main')) check((await u.at()) !== '/admin' && !(await u.text()).includes(DENIED), `the card "${title}" opens ${await u.at()}`)
  }

  // Addresses typed by hand
  for (const [, label, path, allowed] of PAGES) {
    u.requests.length = 0
    await u.open(path)
    const t = await u.text()
    if (allowed) check(!t.includes(DENIED) && !t.includes(MISSING) && (await u.at()).startsWith(path), `may open ${label}`)
    if (allowed && path === '/admin/hoan-tien') check((await u.text('main h1')).trim() === label, `its title is "${label}" too (${await u.text('main h1')})`)
    if (!allowed) {
      check(t.includes(DENIED), `${path} is refused in plain words`)
      const data = u.requests.filter((r) => !/\/staff\/(me|badges)|^OPTIONS/.test(r) && r.includes('/staff/'))
      check(!data.length, `${path} asks for no data (${data.join(', ')})`)
      await u.shot('khong-co-quyen')
    }
  }

  await u.open('/admin/khong-co-trang-nay')
  check((await p.$$eval('main a', (x) => x.some((e) => e.innerText.trim() === 'Về trang đầu khu quản trị' && e.getAttribute('href') === '/admin'))), 'an unknown address leads back to the staff area')

  // Keyboard only
  await u.open('/admin')
  await p.keyboard.press('Tab')
  check((await p.evaluate(() => document.activeElement.innerText.trim())) === 'Bỏ qua điều hướng', 'the first Tab is "Bỏ qua điều hướng"')
  await p.keyboard.press('Enter')
  await u.focusAt('.admin-main h1', '"Bỏ qua điều hướng"')
  await p.evaluate(() => { document.querySelector('.admin')?.setAttribute('tabindex', '-1'); document.querySelector('.admin')?.focus() })
  const order = await tabOrder(p, 15)
  const inside = order.filter((o) => o.inAdmin)
  const reachable = await p.$$eval('.admin :is(a[href],button:not(:disabled),summary,input,select,textarea)', (l) => l.filter((e) => e.getClientRects().length).length)
  check(inside.length >= Math.min(reachable, 14), `Tab reaches the ${reachable} controls of the staff area: ${inside.map((o) => o.name).join(' > ')}`)
  for (const o of inside.filter((x) => !x.visible)) u.fail(`focus cannot be seen on "${o.name}"`)
  if (width < 1024) {
    await p.evaluate(() => [...document.querySelectorAll('button[aria-expanded]')].find((b) => b.innerText.trim().startsWith('Menu'))?.focus())
    await p.keyboard.press('Enter')
    check(await p.$eval(NAV, (n) => n.getClientRects().length > 0).catch(() => false), 'Enter opens the menu')
  }
  await u.close()
  return u
}

const people = []
for (const w of widths) people.push(await run(w).catch((e) => ({ who: `${role} ${w}`, failures: [`the check stopped: ${e.message}`] })))
await browser.close()
finish(people)
