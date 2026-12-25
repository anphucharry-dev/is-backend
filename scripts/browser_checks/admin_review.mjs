// The merged pages of /admin (Hồ sơ người bán, Phiên bản sản phẩm, Khiếu nại): real decisions through their dialogs.
//   node scripts/browser_checks/admin_review.mjs decide 1440   |   decide 390     one application, version, paper, complaint
//   node scripts/browser_checks/admin_review.mjs session                          signing out, signing in, typed addresses
//   node scripts/browser_checks/admin_review.mjs header 1440   |   header 390     the header for a guest, staff, a buyer, and both; long names
//   node scripts/browser_checks/admin_review.mjs lists                            the lists at 1440, 1024 and 390 px
// The parts make their own data, so they can run side by side (see admin_lib.mjs).
import { readFileSync } from 'node:fs'
import { API, apiAs, audit, complaintAbout, EMAIL, finish, launch, must, ownBuyer, pdf, person } from './admin_lib.mjs'

const [part = 'decide', w = '1440'] = process.argv.slice(2)
const catalog = JSON.parse(readFileSync(new URL('../../docs/demo-data/demo_catalog.json', import.meta.url), 'utf8'))
const moderator = await apiAs('staff', EMAIL.moderator)
const HERE = '.admin-main h1'  // after a decision the page changes: the focus must not fall to the start of the document
const people = []
const browser = await launch()

async function register(tag) {
  const get = async (path) => (await fetch(API + path)).json()
  const model = catalog.sellers.find((s) => s.key === 'coba')
  const stamp = String(Date.now()).slice(-9)
  const types = (await get('/document-types')).filter((t) => t.required_for.includes(model.business_type))
  const cats = Object.fromEntries((await get('/categories')).map((c) => [c.category_name, c.category_id]))
  const form = new FormData()
  const shop_name = `Quán Thử ${tag} ${stamp}`
  form.set('data', JSON.stringify({
    account: { shop_name, email: `qa.shop.${tag}.${stamp}@example.com`, password: process.env.QA_PASSWORD, phone: '0901234567', pickup_address: model.address },
    application: { legal_name: `Hộ kinh doanh ${shop_name}`, tax_code: `0${stamp}`, business_type: model.business_type, business_address: model.address, representative_name: 'Người Thử',
      representative_id_no: model.representative_id_no, attp_exempt_basis: 'Bán lẻ hàng bao gói sẵn', category_ids: [cats[model.scopes[0]]] },
    documents: types.map((t, i) => ({ doc_type_id: t.doc_type_id, document_no: `QA-${i}`, issuer: 'UBND', issue_date: '2026-01-05', expiry_date: t.has_expiry ? '2028-01-05' : null, review_due_date: null, file_index: i })),
  }))
  for (const t of types) form.append('files', pdf(`${t.doc_type_id}.pdf`))
  const r = await fetch(`${API}/sellers/register`, { method: 'POST', body: form })
  if (!r.ok) throw new Error(`register: ${r.status} ${(await r.text()).slice(0, 300)}`)
  const { application_id: id } = await r.json()
  return { id, shop_name, category: model.scopes[0], detail: () => must(moderator('GET', `/staff/seller-applications/${id}`), 'application') }
}

/** Open the dialog; one try finds no server; the text is still there; a double press then sends exactly one request. */
async function confirm(u, label, path, typed, message, focus) {
  const kept = () => u.p.evaluate(() => [...document.querySelectorAll('main textarea, dialog[open] textarea, dialog[open] .user-text')].map((e) => e.value ?? e.innerText).join(' | '))
  for (const f of await audit(u.p, 'dialog[open]')) u.fail(`dialog "${label}": ${f}`)
  await u.unreachable(() => u.click(label, 'dialog[open]'))
  const start = Date.now()
  await u.p.waitForSelector('dialog[open] [role=alert]', { timeout: 15000 }).catch(() => {})
  u.check((await u.p.$('dialog[open] [role=alert]')) !== null, `"${label}" without a server: the dialog stays and says so (${Date.now() - start} ms after the page was at rest)`)
  u.check((await kept()).includes(typed), `"${label}" without a server: the text stays`)
  const sent = await u.twice(label, 'dialog[open]')
  u.check(sent.length === 1 && sent[0] === `POST ${path}`, `"${label}" pressed twice sends one request (${sent.join(', ')})`)
  u.check((await u.p.$('dialog[open]')) === null, `"${label}": the dialog is gone`)
  await u.said(message)
  await u.focusAt(focus, `"${label}"`)
}

async function decide(width) {
  const refuse = await register(`tu-choi-${width}`), approve = await register(`duyet-${width}`)
  for (const d of (await approve.detail()).documents) await must(moderator('POST', `/staff/documents/${d.document_id}/check`, { result: 'VALID', verify_source: 'Kiểm thử' }), 'paper')
  // A second version of a demo product, the way its shop makes one.
  const item = catalog.products.find((x) => x.barcode === (width === 1440 ? '2000000000350' : '2000000000381'))
  const seller = await apiAs('seller', catalog.sellers.find((s) => s.key === item.seller).email)
  const product = (await must(seller('GET', '/sellers/me/products'), 'products')).find((x) => x.latest_version.product_name === item.product_name)
  if (product.latest_version.review_status === 'PENDING')  // an earlier run stopped half way
    await must(moderator('POST', `/staff/product-versions/${product.latest_version.version_id}/decision`, { decision: 'APPROVE', reason: 'Chuẩn bị kiểm thử' }), 'approve what is left')
  // First the order and its complaint: while a new version waits for the Moderator, nobody can buy the product.
  const buyer = await ownBuyer(`review${width}`)
  await buyer.cart(product.product_id)
  const { complaint_id: cid } = await complaintAbout(buyer, seller, 'Hộp bị móp, bánh vỡ hết bên trong')
  await buyer.cart(product.product_id)
  const { complaint_id: old } = await complaintAbout(buyer, seller, 'Vụ đã chuyển cấp từ trước')
  await must(moderator('POST', `/staff/complaints/${old}/claim`), 'claim')
  await must(moderator('POST', `/staff/complaints/${old}/escalate`, { note: 'Chuyển cấp trước khi nút này được bỏ' }), 'escalate')
  const version = (await must(seller('POST', `/sellers/me/products/${product.product_id}/versions`), 'new version')).version_id
  await must(seller('POST', `/sellers/me/versions/${version}/submit`), 'submit the version')
  const state = async () => (await must(moderator('GET', `/staff/product-versions/${version}`), 'version')).review_status

  const u = await person(browser, 'moderator', width); people.push(u)
  await u.login()

  // A paper is refused, then the application goes back to the shop.
  await u.open('/admin/ho-so-nguoi-ban')
  await u.open(`/admin/ho-so-nguoi-ban/${refuse.id}`)
  for (const f of await audit(u.p)) u.fail(`application: ${f}`)
  const paper = (await refuse.detail()).documents[0]
  const why = `Ảnh chụp giấy bị mờ (${width})`
  await u.click('Không hợp lệ…', 'main')
  u.check(await u.p.$eval('dialog[open] button[type=submit]', (b) => b.disabled), 'a paper is not refused without a reason')
  await u.fill('Lý do', why, 'dialog[open]')
  await u.shot('paper-dialog')
  await confirm(u, 'Đánh dấu không hợp lệ', `/staff/documents/${paper.document_id}/check`, why, 'Đã ghi: giấy tờ không hợp lệ.', `#paper-${paper.document_id}`)
  const after = (await refuse.detail()).documents.find((d) => d.document_id === paper.document_id)
  u.check(after.check_status === 'INVALID' && after.check_reason === why, 'the paper is refused with that reason')
  u.check((await u.text()).includes(why), 'the page shows the reason')
  u.check(await u.p.$eval('input[name=decision]', (e) => e.disabled), '"Duyệt" is closed now')
  await u.choose('Yêu cầu bổ sung', 'main .decide')
  await u.fill('reason', 'Nộp lại giấy rõ hơn', 'main')
  await u.click('Yêu cầu bổ sung', 'main form')
  await u.shot('application-more-dialog')
  await u.twice('Yêu cầu bổ sung', 'dialog[open]')
  await u.said('Đã gửi yêu cầu bổ sung cho người bán.')
  await u.focusAt(HERE, '"Yêu cầu bổ sung"')
  u.check((await refuse.detail()).status === 'NEED_MORE' && (await u.at()).startsWith('/admin/ho-so-nguoi-ban'), 'the application went back to the shop')

  // An application is approved.
  await u.open(`/admin/ho-so-nguoi-ban/${approve.id}`)
  await u.choose('Duyệt', 'main .decide')
  u.check(await u.p.$$eval('main form button[type=submit]', (b) => b.at(-1).disabled), 'closed until every category has a choice')
  await u.choose('Cấp', 'main .scope-choice')
  await u.fill('reason', 'Hồ sơ đủ, chào mừng cửa hàng', 'main')
  await u.shot('application-ready')
  await u.click('Duyệt hồ sơ', 'main form')
  u.check((await u.text('dialog[open]')).includes(approve.category), 'the dialog names the category')
  await u.shot('application-dialog')
  await confirm(u, 'Duyệt hồ sơ', `/staff/seller-applications/${approve.id}/decision`, 'Hồ sơ đủ, chào mừng cửa hàng', 'Đã duyệt hồ sơ.', HERE)
  const done = await approve.detail()
  u.check(done.status === 'APPROVED' && done.scopes.every((s) => s.scope_status === 'GRANTED') && done.decisions.length === 1, 'approved once, category granted')
  u.check((await u.at()) === '/admin/ho-so-nguoi-ban', `back at the list (${await u.at()})`)

  // A version is refused.
  await u.open(`/admin/phien-ban-san-pham/${version}`)
  for (const f of await audit(u.p)) u.fail(`version: ${f}`)
  await u.choose('Từ chối', 'main .decide')
  await u.fill('reason', 'Ảnh nhãn không khớp với khai báo', 'main')
  await u.shot('version-ready')
  await u.click('Từ chối sản phẩm', 'main form')
  await u.shot('version-dialog')
  await confirm(u, 'Từ chối sản phẩm', `/staff/product-versions/${version}/decision`, 'Ảnh nhãn không khớp với khai báo', 'Đã từ chối sản phẩm.', HERE)
  u.check((await state()) === 'REJECTED', 'the version is refused')
  // The next version is approved, so that the shop can be used again by the next run.
  const next = (await must(seller('POST', `/sellers/me/products/${product.product_id}/versions`), 'next version')).version_id
  await must(seller('POST', `/sellers/me/versions/${next}/submit`), 'submit the next version')
  await u.open(`/admin/phien-ban-san-pham/${next}`)
  await u.choose('Duyệt', 'main .decide')
  await u.fill('reason', 'Đã đối chiếu nhãn', 'main')
  await u.click('Duyệt sản phẩm', 'main form')
  const sent = await u.twice('Duyệt sản phẩm', 'dialog[open]')
  await u.said('Đã duyệt sản phẩm.')
  await u.focusAt(HERE, '"Duyệt sản phẩm"')
  u.check(sent.length === 1 && (await must(moderator('GET', `/staff/product-versions/${next}`), 'version')).review_status === 'APPROVED', 'the next version is approved with one request')

  // A complaint is concluded.
  await u.open(`/admin/khieu-nai/${cid}`)
  const claimed = await u.twice('Nhận xử lý', 'main')
  u.check(claimed.length === 1, `"Nhận xử lý" pressed twice sends one request (${claimed.join(', ')})`)
  await u.said('Bạn đã nhận vụ này.')
  await u.focusAt('#case-act', '"Nhận xử lý"')
  const offered = () => u.p.$$eval('main .decide label', (x) => x.map((e) => e.innerText.trim()).join(' | '))
  u.check(await offered() === 'Khiếu nại đúng | Khiếu nại không đúng | Yêu cầu người mua bổ sung bằng chứng | Hỏi cửa hàng | Đóng, không kết luận', `an open case offers no "Chuyển cấp" (${await offered()})`)
  u.check(!/chuyển cấp/i.test(await u.text()), 'and does not speak of it')
  for (const f of await audit(u.p)) u.fail(`complaint: ${f}`)
  await u.choose('Khiếu nại đúng', 'main .decide')
  await u.fill('case-text', 'Đã xem ảnh, hàng hỏng do đóng gói', 'main')
  await u.shot('complaint-ready')
  await u.click('Kết luận khiếu nại đúng', 'main form')
  await u.shot('complaint-dialog')
  await confirm(u, 'Kết luận khiếu nại đúng', `/staff/complaints/${cid}/resolve`, 'Đã xem ảnh, hàng hỏng do đóng gói', 'Đã kết luận: khiếu nại đúng.', '#case-act')
  const c = await must(moderator('GET', `/staff/complaints/${cid}`), 'complaint')
  u.check(c.status === 'RESOLVED' && c.verification === 'CONFIRMED', 'the complaint is concluded')
  u.check((await u.text()).includes('Đã xem ảnh, hàng hỏng do đóng gói'), 'the page shows the conclusion')
  await u.shot('complaint-done')
  u.check((await u.text()).includes('Nhân viên hỗ trợ') && !(await u.text()).includes('hãy báo nhân viên hỗ trợ'), 'the Moderator reads that Support takes it from here, and is not asked to tell them')

  // A case that was escalated before can still be finished: concluded in one part, closed in the other.
  await u.open(`/admin/khieu-nai/${old}`)
  u.check(await offered() === 'Khiếu nại đúng | Khiếu nại không đúng | Đóng, không kết luận', `an escalated case can be concluded or closed (${await offered()})`)
  for (const f of await audit(u.p)) u.fail(`escalated complaint: ${f}`)
  await u.shot('complaint-escalated')
  const [choice, button, step, words, status] = width === 1440
    ? ['Khiếu nại không đúng', 'Kết luận khiếu nại không đúng', 'resolve', 'Đã kết luận: khiếu nại không đúng.', 'RESOLVED'] : ['Đóng, không kết luận', 'Đóng khiếu nại', 'close', 'Đã đóng khiếu nại.', 'CLOSED']
  const text = `Đã xem lại vụ này (${width})`
  await u.choose(choice, 'main .decide')
  await u.fill('case-text', text, 'main')
  await u.click(button, 'main form')
  await confirm(u, button, `/staff/complaints/${old}/${step}`, text, words, '#case-act')
  u.check((await must(moderator('GET', `/staff/complaints/${old}`), 'escalated complaint')).status === status, `it is ${status} now`)
}

/** Who sees what in the header: a guest, staff only, a buyer only, and both signed in at once. */
async function header(width) {
  const buyer = (await ownBuyer(`header${width}`)).email
  const staffName = (await must(moderator('GET', '/staff/me'), 'me')).full_name
  const look = (u) => u.p.evaluate(() => {
    const h = document.querySelector('header'), seen = (e) => e.getClientRects().length > 0
    const names = [...h.querySelectorAll('a,button')].filter(seen).map((e) => e.innerText.replace(/\s+/g, ' ').trim())
    return { names, text: h.innerText, address: h.textContent.includes('Giao đến'), cart: !!h.querySelector('a[href="/gio-hang"]'), account: !!h.querySelector('details.account') }
  })
  // Below 760 px the shop has always hidden the second link of the top strip, for a guest "Đăng ký" (it stands on the login page too).
  const signedOut = (x) => x.names.includes('Đăng nhập') && x.names.includes('Đăng ký') === (width > 760) && !x.names.includes('Đăng xuất') && x.address && x.cart
  const staffOnly = (x) => !x.names.includes('Đăng nhập') && !x.names.includes('Đăng ký') && x.names.includes('Đăng xuất') && x.text.includes(staffName) && !x.address && !x.cart && !x.account
  const asBuyer = (x) => !x.names.includes('Đăng nhập') && x.account && x.address && x.cart && !x.text.includes(staffName)
  const say = (x) => `${x.names.join(' | ')}${x.address ? ' + address' : ''}${x.cart ? ' + cart' : ''}`
  for (const [name, logins, right, pages] of [
    ['guest', [], signedOut, ['/', '/blog']],
    ['staff', [['staff', EMAIL.moderator]], staffOnly, ['/', '/blog', '/admin', '/admin/khieu-nai']],
    ['buyer', [['buyer', buyer]], asBuyer, ['/', '/blog']],
    ['both', [['staff', EMAIL.moderator], ['buyer', buyer]], asBuyer, ['/', '/blog', '/admin']],
  ]) {
    const u = await person(browser, name, width); people.push(u)
    for (const l of logins) await u.login(...l)
    for (const path of pages) {
      await u.open(path)
      const now = await look(u)
      u.check(right(now), `header at ${path}: ${say(now)}`)
      u.check(now.names.includes('Khu quản trị') === ['staff', 'both'].includes(name), `"Khu quản trị" only for staff at ${path}`)
      // With the account menu open: a closed one still counts as drawn, but its links have no text.
      const menu = (open) => u.p.evaluate((o) => { const d = document.querySelector('header details.account'); if (d) d.open = o }, open)
      await menu(true)
      for (const f of await audit(u.p, 'header')) u.fail(`header at ${path}: ${f}`)
      await menu(false)
      await u.shot(`header${path.replaceAll('/', '-')}`)
    }
    if (name === 'staff') {
      // Signing out in the header, on a page of the shop: from then on a guest, also in the staff area.
      await u.open('/blog')
      await u.click('Đăng xuất', 'header')
      const after = await look(u)
      u.check(signedOut(after) && !after.names.includes('Khu quản trị'), `signed out in the header: ${say(after)}`)
      await u.open('/admin')
      u.check((await u.at()) === '/dang-nhap', `and the staff area asks to sign in (${await u.at()})`)
    }
    if (name === 'both') {
      // Staff sign out in the staff area: the buyer stays signed in.
      await u.open('/admin')
      await u.click('Đăng xuất', 'main')
      await u.open('/')
      const after = await look(u)
      u.check(asBuyer(after) && !after.names.includes('Khu quản trị'), `the buyer is still signed in: ${say(after)}`)
    }
    await u.close()
  }
}

/** The top strip of a staff-only session with short and long names, at the widths where its rules change and beside them. */
async function strip(widths) {
  for (const name of [null, 'Nguyễn Hoàng Phương Uyên Thảo Trang', 'Nguyễn Hoàng Phương Uyên Thảo Trang (Nhóm hỗ trợ người mua)']) {
    const u = await person(browser, 'moderator', widths[0]); people.push(u)
    await u.login()
    if (name) {  // the same answer of the server with another name
      await u.p.setRequestInterception(true)
      u.p.on('request', async (r) => {
        if (r.method() !== 'GET' || r.url() !== `${API}/staff/me`) return r.continue()
        const me = await must(moderator('GET', '/staff/me'), 'me')
        await r.respond({ status: 200, headers: { 'access-control-allow-origin': new URL(u.p.url()).origin, 'access-control-allow-credentials': 'true' }, contentType: 'application/json', body: JSON.stringify({ ...me, full_name: name }) })
      })
    }
    for (const path of ['/blog', '/admin']) {
      await u.open(path)
      const wrong = []
      for (const w of widths) {
        await u.p.setViewport({ width: w, height: 800 })
        await u.p.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
        const m = await u.p.evaluate(() => {
          const t = document.querySelector('header .topbar-in'), seen = (e) => e.getClientRects().length > 0
          const items = [...t.querySelectorAll('a,button,.top-name')].filter(seen), out = t.querySelector('.top-me button'), r = out.getBoundingClientRect()
          const lines = (e) => { const q = document.createRange(); q.selectNodeContents(e); return new Set([...q.getClientRects()].filter((x) => x.width > 1 && x.height > 8).map((x) => Math.round(x.top / 6))).size }
          const boxes = items.map((e) => e.getBoundingClientRect()).sort((x, y) => x.left - y.left)
          return {
            sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            lines: Math.max(...items.map(lines)), rows: new Set(items.map((e) => { const q = e.getBoundingClientRect(); return Math.round((q.top + q.height / 2) / 4) })).size,
            overlap: boxes.some((x, i) => i > 0 && x.left < boxes[i - 1].right - 1),
            out: r.left >= 0 && r.right <= document.documentElement.clientWidth && out.scrollWidth <= out.clientWidth && document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === out,
            name: Math.round(t.querySelector('.top-name').getBoundingClientRect().width), text: t.querySelector('.top-name').textContent,
          }
        })
        if (name && m.text !== name) wrong.push(`${w}: the name was not replaced`)
        if (m.sideways > 0 || m.lines !== 1 || m.rows !== 1 || m.overlap || !m.out || m.name < 40) wrong.push(`${w}: ${JSON.stringify(m)}`)
      }
      u.check(!wrong.length, `strip at ${path}, a name of ${name?.length ?? 'normal'} characters, ${widths.join(' ')} px: one line, nothing sideways, "Đăng xuất" in sight${wrong.map((x) => `\n    ${x}`).join('')}`)
    }
    await u.close()
  }
}

async function session() {
  // The way back to the staff area stands in the header of the shop, for staff only.
  const link = (x) => x.p.$$eval('header a[href="/admin"]', (l) => l.map((e) => e.innerText.trim()).join())
  const shop = catalog.sellers.find((s) => s.key === 'coba').email
  for (const [name, email] of [['guest'], ['buyer', (await ownBuyer('session')).email], ['seller', shop]]) {
    const x = await person(browser, name, 1440); people.push(x)
    if (email) await x.login(name, email)
    await x.open('/')
    x.check((await link(x)) === '', `no "Khu quản trị" in the header (${await link(x)})`)
    await x.close()
  }
  const u = await person(browser, 'moderator', 1440); people.push(u)
  await u.login()
  await u.open('/')
  u.check((await link(u)) === 'Khu quản trị', `"Khu quản trị" in the header of the shop (${await link(u)})`)
  await u.click('Khu quản trị', 'header')
  u.check((await u.at()) === '/admin', `and it leads there (${await u.at()})`)
  await u.open('/admin/phien-ban-san-pham')
  await u.click('Đăng xuất', 'main')
  u.check((await u.at()) === '/dang-nhap', `signed out: the login page (${await u.at()})`)
  u.check((await link(u)) === '', 'and "Khu quản trị" is gone from the header')
  await u.signIn('staff', EMAIL.support)
  u.check((await u.at()) === '/admin', `the next person starts at Tổng quan (${await u.at()})`)
  u.check(!(await u.text('body')).includes('Bạn không có quyền xem trang này'), 'and sees no refusal')
  await u.close()
  for (const [name, address] of [['support', '/admin/khieu-nai?trang-thai=ALL'], ['moderator', '/admin/phien-ban-san-pham?trang-thai=APPROVED']]) {
    const v = await person(browser, name, 390); people.push(v)
    await v.open(address)
    v.check((await v.at()) === '/dang-nhap', 'a typed address asks to sign in first')
    await v.signIn()
    v.check((await v.at()) === address, `and comes back to it (${await v.at()})`)
    await v.close()
  }
}

async function lists() {
  for (const width of [1440, 1024, 390]) {
    const u = await person(browser, 'moderator', width); people.push(u)
    await u.login()
    for (const [name, path, columns] of [['ho-so', '/admin/ho-so-nguoi-ban?trang-thai=APPROVED', 4], ['phien-ban', '/admin/phien-ban-san-pham?trang-thai=APPROVED', 4], ['khieu-nai', '/admin/khieu-nai?trang-thai=ALL', 5]]) {
      await u.open(path)
      const t = await u.p.evaluate(() => ({
        rows: document.querySelectorAll('main table.data tbody tr').length, columns: document.querySelectorAll('main table.data thead th').length,
        links: [...document.querySelectorAll('main table.data tbody tr')].every((r) => r.cells[0].querySelector('a')), wide: [...document.querySelectorAll('main .table-wrap')].some((e) => e.scrollWidth > e.clientWidth + 1),
      }))
      u.check(t.rows > 0 && t.columns === columns && t.links, `${name}: ${t.rows} rows, ${t.columns} columns, the first cell is the link`)
      u.check(!t.wide, `${name}: the table itself does not scroll sideways`)
      for (const f of await audit(u.p)) u.fail(`${name}: ${f}`)
      await u.shot(`list-${name}`)
      const label = await u.p.$eval('main table.data tbody a', (a) => a.innerText.trim())
      await u.click(label, 'main table.data tbody')
      u.check((await u.at()).startsWith(`${path.split('?')[0]}/`), `${name}: the link opens the case (${await u.at()})`)
      await (name === 'khieu-nai' ? u.click('Khiếu nại', 'main .crumbs') : u.click('←', 'main'))
      u.check((await u.at()) === path, `${name}: the way back keeps the filter (${await u.at()})`)
    }
    await u.close()
  }
}

try {
  if (part === 'decide') await decide(Number(w))
  else if (part === 'session') await session()
  else if (part === 'header') { await header(Number(w)); await strip(Number(w) === 390 ? [320, 340, 360, 390, 480, 490, 550] : [760, 850, 861, 1024, 1440]) }
  else await lists()
} catch (e) {
  if (!people.length) throw e
  people[0].failures.push(`stopped: ${e.stack}`)
} finally { await browser.close() }
finish(people)
