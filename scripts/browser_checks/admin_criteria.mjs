// Package 6 of /admin, story of the task: the Administrator adds an ingredient that takes products out of the Vegan
// filter, sees the numbers before anything changes, and retires it again; then a paper of a category from new to removed.
// The filters of buyers are shared, so the widths take turns for that part by themselves:
//   node scripts/browser_checks/admin_criteria.mjs 1440   |   ... 390      (see admin_lib.mjs)
import { alone, API, apiAs, audit, EMAIL, finish, launch, must, person } from './admin_lib.mjs'

const width = Number(process.argv[2] ?? 1440)
const stamp = String(Date.now()).slice(-6)
const ITEM = `Lá thử ${width} ${stamp}`, PAPER = `Giấy thử ${width} ${stamp}`, WHY = `Kiểm thử tiêu chí (${width})`
// The plan freezes the names of tabs and buttons. These field labels are ours: change them here if the page says it otherwise.
const FIELD = { item: 'Tên nguyên liệu', animal: 'động vật', paper: 'Tên loại giấy tờ', forProducts: 'Sản phẩm', reason: 'Lý do', category: 'Nhóm hàng', type: 'Loại giấy tờ' }
const admin = await apiAs('staff', EMAIL.admin)
const vegan = async () => (await (await fetch(`${API}/products/search?diet=VEGAN`)).json()).total
const items = () => must(admin('GET', '/staff/criteria/avoid-items'), 'ingredients')
const papers = () => must(admin('GET', '/staff/criteria/document-types'), 'papers')
const categories = await must(admin('GET', '/categories'), 'categories')
const category = categories.at(width === 1440 ? -1 : -2)
const needs = () => must(admin('GET', `/staff/criteria/categories/${category.category_id}/required-documents`), 'papers of the category')

const browser = await launch()
const people = []
const enter = async (name) => { const u = await person(browser, name, width); people.push(u); await u.login(); return u }
/** Fill the reason in the open dialog or form, look it over, press its button twice at once. */
const confirm = async (u, label, shot) => {
  const scope = (await u.p.$('dialog[open]')) ? 'dialog[open]' : 'main'
  if (await u.p.$(`${scope} textarea`)) await u.fill(FIELD.reason, WHY, scope)
  for (const f of await audit(u.p, scope)) u.fail(`"${label}": ${f}`)
  if (scope !== 'main' && label.startsWith('Thêm')) await u.buttonsInSight(label)
  await u.shot(shot)
  const sent = await u.twice(label, scope)
  u.check(sent.length === 1, `"${label}" pressed twice sends one request (${sent.join(', ')})`)
}
try {
  const a = await enter('admin')
  await alone('criteria', async () => {
    try {
      const before = await vegan()
      // The server counts approved products of active shops, also those without stock today (docs/business-rules.md, UC17).
      const refused = await admin('POST', '/staff/criteria/avoid-items', { item_name: ITEM, is_animal_product: true, is_mandatory: false, reason: WHY })
      const told = refused.body.error?.details?.products_leaving_vegan_filter
      await a.open('/admin/tieu-chi?muc=nguyen-lieu')
      a.check((await a.text()).includes('Bộ lọc của người mua đổi ngay') && (await a.text()).includes('không bị sửa'), 'the page says what a change does')
      for (const f of await audit(a.p)) a.fail(`ingredients: ${f}`)
      await a.shot('criteria-items')
      await a.click('Thêm nguyên liệu', 'main')
      const form = (await a.p.$('dialog[open]')) ? 'dialog[open]' : 'main'
      await a.fill(FIELD.item, ITEM, form)
      await a.choose(FIELD.animal, form)
      const n = a.sent.length
      a.expect([{ status: 409, path: '/staff/criteria/avoid-items' }])
      await confirm(a, 'Thêm nguyên liệu', 'criteria-item-new')
      a.expect([])
      const first = JSON.parse(a.sent[n]?.body ?? '{}')
      a.check(first.item_name === ITEM && first.is_animal_product === true && first.confirm_impact !== true, 'the first request does not confirm anything')
      a.check((await vegan()) === before && !(await items()).some((i) => i.item_name === ITEM), 'nothing has changed yet')
      const asked = await a.text((await a.p.$('dialog[open]')) ? 'dialog[open]' : 'main')
      a.check(before > 0 && told >= before && asked.includes(`${told} sản phẩm`), `the question names the ${told} products the server counts (${before} are in the filter now)`)
      a.check(!/VEGAN|confirm|impact/i.test(asked.replaceAll('Thuần chay', '')), 'no code words in the question')
      await a.shot('criteria-impact')
      await a.click('Vẫn áp dụng')
      const last = JSON.parse(a.sent.at(-1).body)
      await a.focusAt('.admin-main h1', 'adding an ingredient')
      a.check(last.confirm_impact === true && last.item_name === ITEM && last.reason === WHY, 'the second one does, with everything that was typed')
      a.check((await vegan()) === 0 && (await items()).some((i) => i.item_name === ITEM && i.is_active), 'the numbers were true: these products left the filter')
      const b = await person(browser, 'buyer', width)
      people.push(b)
      await b.open('/tim-kiem')
      b.check((await b.p.evaluate(() => document.body.textContent)).includes(ITEM), 'a buyer can already avoid it')
      await b.close()

      // Retire it, and start to use it again: it asks again.
      const row = () => a.card(ITEM, 'main :is(li,tr)')
      await a.click('Ngừng dùng', await row())
      if (await a.p.$('dialog[open]')) await confirm(a, 'Ngừng dùng', 'criteria-item-retire')
      await a.focusAt('.admin-main h1', '"Ngừng dùng"')
      a.check((await vegan()) === before && (await items()).find((i) => i.item_name === ITEM).is_active === false, 'retired: every product is back in the filter')
      a.expect([{ status: 409, path: '/staff/criteria/avoid-items/' }])
      await a.click('Dùng lại', await row())
      if (await a.p.$('dialog[open]')) await confirm(a, 'Dùng lại', 'criteria-item-again')
      a.expect([])
      a.check((await a.text((await a.p.$('dialog[open]')) ? 'dialog[open]' : 'main')).includes(`${told} sản phẩm`), '"Dùng lại" shows the numbers first')
      await a.click('Quay lại')
      a.check((await vegan()) === before && (await items()).find((i) => i.item_name === ITEM).is_active === false, '"Quay lại" changes nothing')
    } finally {
      const left = (await items()).find((i) => i.item_name === ITEM && i.is_active)
      if (left) await must(admin('PUT', `/staff/criteria/avoid-items/${left.avoid_item_id}`, { is_active: false, reason: 'Kết thúc kiểm thử' }), 'retire the test ingredient')
    }
  })

  // A paper, from the list of papers to one category and out again.
  await a.open('/admin/tieu-chi?muc=giay-to')
  a.check((await a.text()).includes('Không sửa giấy tờ đã nộp và không gỡ sản phẩm đang bán') && (await a.text()).includes('kể cả hồ sơ đang chờ'), 'the page says what a change of papers does')
  a.check(!/\b(SELLER|PRODUCT|NONE|HOUSEHOLD|ENTERPRISE)\b/.test(await a.text()), 'no code words on the page')
  for (const f of await audit(a.p)) a.fail(`papers: ${f}`)
  await a.shot('criteria-papers')
  await a.click('Thêm loại giấy tờ', 'main')
  const form = (await a.p.$('dialog[open]')) ? 'dialog[open]' : 'main'
  await a.fill(FIELD.paper, PAPER, form)
  await a.choose(FIELD.forProducts, form)
  await confirm(a, 'Thêm loại giấy tờ', 'criteria-paper-new')
  await a.said('Đã thêm loại giấy tờ.')
  await a.focusAt('.admin-main h1', 'adding a paper')
  const paper = (await papers()).find((t) => t.type_name === PAPER)
  a.check(paper?.applies_to === 'PRODUCT' && paper.seller_requirement === 'NONE' && (await a.text()).includes(PAPER), 'the paper exists and is in the list without a refresh')

  await a.click('Giấy tờ theo nhóm hàng', 'main')
  a.check((await a.at()).includes('muc=nhom-hang'), 'the tab is in the address')
  await a.pick(FIELD.category, category.category_name)
  await a.click('Thêm giấy tờ', 'main')
  const add = (await a.p.$('dialog[open]')) ? 'dialog[open]' : 'main'
  if (await a.p.$(`${add} select`)) await a.pick(FIELD.type, PAPER, add)
  else await a.choose(PAPER, add)
  await a.choose('Không bắt buộc', add)
  await confirm(a, 'Thêm giấy tờ', 'criteria-need-new')
  const mine = async () => (await needs()).find((x) => x.type_name === PAPER)
  a.check((await mine())?.is_mandatory === false, 'the category asks for it, not mandatory')
  const row = () => a.card(PAPER, 'main :is(li,tr)')
  for (const [label, mandatory, shot] of [['Chuyển thành bắt buộc', true, 'criteria-need-on'], ['Chuyển thành không bắt buộc', false, 'criteria-need-off']]) {
    await a.click(label, await row())
    await confirm(a, label, shot)
    await a.focusAt('.admin-main h1', `"${label}"`)
    a.check((await mine())?.is_mandatory === mandatory, `"${label}" is done`)
  }
  for (const f of await audit(a.p)) a.fail(`papers of a category: ${f}`)
  await a.shot('criteria-needs')
  await a.click('Bỏ khỏi nhóm hàng', await row())
  await confirm(a, 'Bỏ khỏi nhóm hàng', 'criteria-need-remove')
  await a.focusAt('.admin-main h1', '"Bỏ khỏi nhóm hàng"')
  a.check((await mine()) === undefined && !(await a.text()).includes(PAPER), 'removed, and gone from the page')
  await a.p.goBack({ waitUntil: 'networkidle0' })
  a.check((await a.at()).startsWith('/admin/tieu-chi'), 'Back stays among the criteria')

  const m = await enter('moderator')
  await m.open('/admin/tieu-chi')
  m.check((await m.text()).includes('Bạn không có quyền xem trang này') && !m.requests.some((r) => r.includes('/staff/criteria')), 'a Moderator is refused and nothing is asked for')
} catch (e) {
  if (!people.length) throw e
  people[0].failures.push(`stopped: ${e.stack}`)
} finally {
  const left = (await needs()).find((x) => x.type_name === PAPER)
  if (left) await must(admin('POST', `/staff/criteria/categories/${category.category_id}/required-documents/${left.doc_type_id}/remove`, { reason: 'Kết thúc kiểm thử', expected_updated_at: left.updated_at }), 'remove the test paper')
  await browser.close()
}
finish(people)
