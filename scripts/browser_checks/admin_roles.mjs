// Package 5 of /admin, story of the task: the Administrator gives a permission and lowers a limit, both reach a Moderator
// who stays signed in, then everything is put back. The matrix is shared, so the widths take turns by themselves:
//   node scripts/browser_checks/admin_roles.mjs 1440   |   ... 390      (see admin_lib.mjs)
// Not side by side with admin_overview.mjs, which checks the whole menu of a Moderator.
import { alone, apiAs, audit, cancelledAfterPaying, EMAIL, finish, launch, must, ownBuyer, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const LOWER = 1000
const WHY = `Phân công lại trong lúc kiểm thử (${width})`
const admin = await apiAs('staff', EMAIL.admin), moderator = await apiAs('staff', EMAIL.moderator)
const roles = () => must(admin('GET', '/staff/roles'), 'roles')
const matrix = async () => JSON.stringify((await roles()).map((r) => [r.role_name, r.grants.map((g) => [g.permission_code, g.max_amount]).sort()]))
const grant = async (code) => { const r = (await roles()).find((x) => x.role_name === 'Moderator'); return { role: r.role_id, ...r.grants.find((g) => g.permission_code === code) } }

// Data: a refund of a cancelled order that a Moderator may decide with today's limit and not with the lower one.
const seller = await apiAs('seller', 'hatsen@demo.example.com')
const product = (await must(seller('GET', '/sellers/me/products'), 'products')).filter((x) => x.is_purchasable && x.available_quantity >= 5).at(width === 1440 ? -1 : -2)
const refund = await cancelledAfterPaying(await ownBuyer(`roles${width}`), product.product_id, 1)

const browser = await launch()
const people = []
const enter = async (name) => { const u = await person(browser, name, width); people.push(u); await u.login(); return u }
await alone('matrix', async () => {
  const before = await matrix(), limit = (await grant('REFUND_APPROVE')).max_amount
  try {
    const m = await enter('moderator'), a = await enter('admin')  // both sign in once, before anything changes
    const menu = () => m.p.evaluate(() => [...document.querySelectorAll('nav[aria-label="Khu quản trị"] a')].map((e) => e.textContent.trim()))
    m.check(!(await menu()).some((x) => x.startsWith('Nhật ký')) && (await moderator('GET', '/staff/audit-log')).status === 403, 'a Moderator may not read the log')
    await m.open('/admin/hoan-tien')
    m.check((await m.text(await m.card(`đơn #${refund.shop_order_id}`))).includes('Duyệt hoàn tiền'), 'this refund is within the limit of today')

    await a.open('/admin/phan-quyen')
    await a.pick('Vai trò', 'Kiểm duyệt viên')
    const text = await a.text()
    a.check(text.includes('Duyệt hồ sơ người bán') && !/\b(Moderator|Administrator|Support)\b/.test(text), 'permissions and roles are written as words')
    for (const f of await audit(a.p)) a.fail(`roles: ${f}`)
    await a.shot('roles')

    // The server fails for a moment: one press on "Thử lại" brings the whole page back.
    const reads = ['/staff/roles', '/staff/permissions', '/staff/accounts']
    await a.failing(reads, async () => {
      await a.p.reload({ waitUntil: 'networkidle0' })
      await a.p.waitForFunction(() => [...document.querySelectorAll('main button')].some((b) => b.innerText.trim() === 'Thử lại'), { timeout: 15000 }).catch(() => a.fail('no "Thử lại" when the page cannot be read'))
      await a.idle()
    })
    await a.click('Thử lại', 'main')
    a.check((await a.text()).includes('Quyền đang có') && !(await a.text()).includes('Thử lại'), 'one press on "Thử lại" brings Phân quyền back')
    await a.pick('Vai trò', 'Kiểm duyệt viên')

    // Give one permission.
    await a.click('Cấp quyền: Xem nhật ký', 'main')
    let dialog = await a.text('dialog[open]')
    a.check(/\d+ người đang hoạt động/.test(dialog) && dialog.includes('ngay'), 'the dialog says how many people and that it applies at once')
    a.check(await a.p.$eval('dialog[open] button[type=submit]', (b) => b.disabled), 'closed without a reason')
    await a.fill('Lý do', WHY, 'dialog[open]')
    for (const f of await audit(a.p, 'dialog[open]')) a.fail(`dialog: ${f}`)
    await a.shot('roles-grant-dialog')
    const sent = await a.twice('Cấp quyền', 'dialog[open]')
    a.check(sent.length === 1, `"Cấp quyền" pressed twice sends one request (${sent.join(', ')})`)
    await a.said('Đã cấp quyền.')
    await a.focusAt('.admin-main h1', '"Cấp quyền"')
    a.check((await moderator('GET', '/staff/audit-log')).status === 200, 'the token of before already reads the log')
    await m.p.reload({ waitUntil: 'networkidle0' })
    m.check((await menu()).some((x) => x.startsWith('Nhật ký')), 'the menu of the Moderator shows it without signing in again')

    // Lower the limit; an empty amount is an error, and somebody else's change is told without losing what was typed.
    await a.click('Đổi hạn mức', 'main')
    await a.choose('Tối đa', 'dialog[open]')
    await a.buttonsInSight('Đổi hạn mức')
    await a.fill('Số tiền tối đa', ' ', 'dialog[open]')
    await a.fill('Lý do', WHY, 'dialog[open]')
    a.check(await a.p.$eval('dialog[open] button[type=submit]', (b) => b.disabled), 'an empty amount is an error, not "không giới hạn"')
    await a.fill('Số tiền tối đa', String(LOWER), 'dialog[open]')
    const now = await grant('REFUND_APPROVE')
    await must(admin('PUT', `/staff/roles/${now.role}/permissions/REFUND_APPROVE`, { max_amount: 400000, reason: 'Người khác sửa trước', expected_updated_at: now.updated_at }), 'a change by somebody else')
    a.expect([{ status: 409, path: '/permissions/REFUND_APPROVE' }])
    await a.click('Đổi hạn mức', 'dialog[open]')
    a.expect([])
    dialog = await a.text('dialog[open]')
    a.check(dialog.includes('Người khác vừa sửa quyền này, đây là bản mới nhất') && dialog.includes('400.000'), 'told that somebody else changed it, with the new value')
    a.check(await a.p.$$eval('dialog[open] :is(input,textarea)', (x, w) => x.some((e) => e.value === w[0]) && x.some((e) => e.value.replace(/\D/g, '') === w[1]), [WHY, String(LOWER)]), 'the typed reason and limit are kept')
    await a.shot('roles-stale')
    await a.click('Đổi hạn mức', 'dialog[open]')
    a.check((await a.p.$('dialog[open]')) === null && (await grant('REFUND_APPROVE')).max_amount === LOWER, 'the second press applies the new limit')
    await a.said('Đã đổi hạn mức.')
    await a.focusAt('.admin-main h1', '"Đổi hạn mức"')
    await m.open('/admin/hoan-tien')
    const card = await m.text(await m.card(`đơn #${refund.shop_order_id}`))
    m.check(card.includes('Chuyển quản trị viên') && !card.includes('Duyệt hoàn tiền'), 'the same refund is now above the limit of the signed-in Moderator')
    await m.shot('roles-moderator-limited')

    // Put both back, on the page.
    await a.click('Đổi hạn mức', 'main')
    await a.choose(limit === null ? 'Không giới hạn' : 'Tối đa', 'dialog[open]')
    if (limit !== null) await a.fill('Số tiền tối đa', String(limit), 'dialog[open]')
    await a.fill('Lý do', 'Trả lại hạn mức cũ', 'dialog[open]')
    await a.click('Đổi hạn mức', 'dialog[open]')
    await a.click('Thu hồi quyền: Xem nhật ký', 'main')
    await a.fill('Lý do', 'Trả lại như cũ', 'dialog[open]')
    await a.click('Thu hồi quyền', 'dialog[open]')
    await a.said('Đã thu hồi quyền.')
    await a.focusAt('.admin-main h1', '"Thu hồi quyền"')
    a.check((await matrix()) === before, 'the matrix is exactly as before')
    m.check((await moderator('GET', '/staff/audit-log')).status === 403, 'the Moderator is refused again at once')

    // People: the last person who can change permissions cannot lose the role, and the reason stands beside the button.
    await a.click('Nhân viên', 'main')
    a.check((await a.text()).includes('dòng lệnh'), 'the page says where accounts are created')
    const own = await a.card(EMAIL.admin, 'main li.person')
    a.check((await a.p.$$eval(`${own} button`, (b) => b.find((e) => e.innerText.includes('Gỡ vai trò'))?.disabled)) === true && (await a.text(own)).includes('không còn ai'), 'the last administrator cannot be removed, and it says why')
    for (const f of await audit(a.p)) a.fail(`people: ${f}`)
    await a.shot('roles-people')
  } catch (e) {
    if (!people.length) throw e
    people[0].failures.push(`stopped: ${e.stack}`)
  } finally {  // whatever happened above, the next person finds the matrix of before
    const g = await grant('REFUND_APPROVE'), log = await grant('AUDIT_VIEW')
    if (g.max_amount !== limit) await must(admin('PUT', `/staff/roles/${g.role}/permissions/REFUND_APPROVE`, { max_amount: limit, reason: 'Kết thúc kiểm thử', expected_updated_at: g.updated_at }), 'restore the limit')
    if (log.updated_at) await must(admin('POST', `/staff/roles/${log.role}/permissions/AUDIT_VIEW/revoke`, { reason: 'Kết thúc kiểm thử', expected_updated_at: log.updated_at }), 'take the permission back')
  }
}).finally(() => browser.close())
finish(people)
