// Shared by the browser checks of the staff area /admin: sign in as a role, open a page, take a screenshot, and collect
// as failures every console error, failed request nobody expected, and page that scrolls sideways.
//
// Needs the isolated stack (scripts/qa_stack.py: API :8010, web :5180), Chrome, and puppeteer-core in a scratch folder:
//   cd <scratch folder>; npm i puppeteer-core;  $env:PUPPETEER_DIR="<scratch folder>"
//   .venv\Scripts\python -m scripts.qa_stack run -- node scripts/browser_checks/admin_overview.mjs admin 1440
// `run` puts QA_PASSWORD in the environment. Never write a password in these files, never print it.
import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'
import { createServer } from 'node:net'
import { join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const from = createRequire(join(process.env.PUPPETEER_DIR ?? process.cwd(), 'noop.js'))
const loaded = await import(pathToFileURL(from.resolve('puppeteer-core')).href)
const puppeteer = loaded.default?.launch ? loaded.default : loaded

export const WEB = process.env.QA_WEB ?? 'http://localhost:5180'
export const API = process.env.QA_API ?? 'http://localhost:8010'
if (![WEB, API].every((u) => ['localhost', '127.0.0.1'].includes(new URL(u).hostname)) || /:(8000|5173)$/.test(WEB + API))
  throw new Error('Only the isolated local stack (scripts/qa_stack.py) may be checked')
const PASSWORD = process.env.QA_PASSWORD
if (!PASSWORD) throw new Error('Set QA_PASSWORD (scripts/qa_stack.py run does it)')
export const EMAIL = { moderator: 'qa.moderator@example.com', support: 'qa.support@example.com', admin: 'qa.admin@example.com', buyer: 'qa.buyer@example.com' }
export const HEIGHT = { 1440: 900, 1024: 768, 390: 844 }
const SHOTS = process.env.QA_SHOTS
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** Call the API as a role, to prepare data or to compare the page with it. */
export async function apiAs(kind, email) {
  const r = await fetch(`${API}/auth/${kind}/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: PASSWORD }) })
  if (!r.ok) throw new Error(`login ${email}: ${r.status}`)
  const { access_token: token } = await r.json()
  return async (method, path, json) => {  // json, or a FormData for the endpoints that take files
    const form = json instanceof FormData
    const a = await fetch(API + path, { method, headers: { Authorization: `Bearer ${token}`, ...(json && !form ? { 'Content-Type': 'application/json' } : {}) }, body: form ? json : json && JSON.stringify(json) })
    return { status: a.status, body: a.headers.get('content-type')?.includes('json') ? await a.json() : null }
  }
}

/** The body of an answer that must succeed: preparing data never goes on after a refusal. */
export async function must(answer, what) {
  const { status, body } = await answer
  if (status >= 300) throw new Error(`${what}: ${status} ${JSON.stringify(body)?.slice(0, 300)}`)
  return body
}

/** A buyer of this run's own (made once, then reused), with an address: parts that run side by side share no cart. */
export async function ownBuyer(tag) {
  const email = `qa.buyer.${tag}@example.com`
  const r = await fetch(`${API}/buyers`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full_name: `Khách kiểm thử ${tag}`, email, password: PASSWORD, phone: '0901234567' }) })
  if (![201, 409].includes(r.status)) throw new Error(`buyer ${email}: ${r.status}`)
  const api = await apiAs('buyer', email)
  const known = await must(api('GET', '/buyers/me/addresses'), 'addresses')
  const address = known[0] ?? await must(api('POST', '/buyers/me/addresses', { recipient_name: 'Khách kiểm thử', phone: '0901234567', street: '5 Nguyễn Huệ', ward: 'Bến Nghé', province: 'TP. Hồ Chí Minh', is_default: true }), 'address')
  return {
    email, api,
    /** The cart holds exactly this product afterwards. */
    async cart(productId, quantity = 1) {
      for (const s of (await must(api('GET', '/buyers/me/cart'), 'cart')).shops) for (const l of s.lines) await must(api('DELETE', `/buyers/me/cart/items/${l.product_id}`), 'empty the cart')
      await must(api('PUT', `/buyers/me/cart/items/${productId}`, { quantity }), 'cart line')
      const quote = await must(api('POST', '/buyers/me/quotes', { address_id: address.address_id }), 'quote')
      if (!quote.ready) throw new Error(`the cart is not ready: ${JSON.stringify(quote).slice(0, 300)}`)
    },
    /** Order what is in the cart; the raw answer, because some checks expect a refusal. */
    order: (method = 'COD') => api('POST', '/buyers/me/orders', { address_id: address.address_id, payment_method: method, request_key: `qa-${tag}-${Date.now()}` }),
  }
}

/** An online order of this product with its charge. `answer` is what the pretended gateway says: 'paid', 'wrong amount' or nothing yet. */
export async function onlineOrder(buyer, productId, quantity, answer) {
  await buyer.cart(productId, quantity)
  const order = await must(buyer.order('ONLINE'), 'an online order')
  const charge = await must(buyer.api('POST', `/buyers/me/orders/${order.order_id}/payments`), 'a charge')
  if (answer === 'paid') await must(buyer.api('POST', `/demo/payments/${charge.txn_id}/result`, { result: 'SUCCESS' }), 'the payment')
  if (answer === 'wrong amount') gatewayAnswers(charge.request_ref, charge.amount - 1000)
  return { order_id: order.order_id, shop_order_id: order.shop_orders[0].shop_order_id, charge }
}

/** Paid online, then cancelled by the buyer: the system opens a refund that has no complaint. */
export async function cancelledAfterPaying(buyer, productId, quantity) {
  const o = await onlineOrder(buyer, productId, quantity, 'paid')
  await must(buyer.api('POST', `/buyers/me/shop-orders/${o.shop_order_id}/cancel`, { reason: 'Đổi ý' }), 'cancel')
  return { ...o, amount: o.charge.amount }
}

/** An answer the demo buttons never give. The signature is made by the app's own code; no secret passes through here. */
export function gatewayAnswers(requestRef, amount) {
  const root = fileURLToPath(new URL('../../', import.meta.url))
  execFileSync(join(root, '.venv/Scripts/python.exe'), ['-m', 'scripts.browser_checks.gateway_answer', requestRef, String(amount)], { cwd: root, env: { ...process.env, QA_API: API } })
}

/** Runs `step` while no other script holds the same turn: for the few things all widths share (the matrix, the filters). */
export async function alone(turn, step) {
  const port = { matrix: 18011, criteria: 18012 }[turn]
  const server = createServer()
  for (const start = Date.now(); ;) {
    if (await new Promise((done) => server.once('error', () => done(false)).listen(port, '127.0.0.1', () => done(true)))) break
    if (Date.now() - start > 180000) throw new Error(`waited three minutes for the turn "${turn}"`)
    await sleep(500)
  }
  server.removeAllListeners('error')
  try { return await step() } finally { await new Promise((done) => server.close(done)) }
}

/** An order of what is in the buyer's cart, delivered, with a complaint about it. */
export async function complaintAbout(buyer, seller, description) {
  const so = (await must(buyer.order(), 'an order')).shop_orders[0]
  await must(seller('POST', `/sellers/me/shop-orders/${so.shop_order_id}/accept`), 'accept')
  const { shipment_id: shipment } = await must(seller('POST', `/sellers/me/shop-orders/${so.shop_order_id}/shipments`, { request_ref: `qa-ship-${so.shop_order_id}` }), 'waybill')
  for (const milestone of ['PICKED_UP', 'IN_TRANSIT', 'DELIVERED']) await must(seller('POST', `/demo/shipments/${shipment}/events`, { milestone }), milestone)
  const form = new FormData()
  for (const [k, v] of Object.entries({ shop_order_id: so.shop_order_id, line_id: so.lines[0].line_id, issue_type: 'DAMAGED', description })) form.set(k, String(v))
  form.append('files', pdf('anh-chup.pdf'))
  return must(buyer.api('POST', '/buyers/me/complaints', form), 'complaint')
}

/** A small valid PDF for the forms that need a file. */
export const pdf = (name) => new File(['%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n'], name, { type: 'application/pdf' })

export async function launch() {
  return puppeteer.launch({ executablePath: process.env.CHROME_PATH ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
}

/** One person in a browser window of their own (separate storage), at one width. */
export async function person(browser, name, width = 1440) {
  const context = await browser.createBrowserContext()
  const p = await context.newPage()
  await p.setViewport({ width, height: HEIGHT[width] ?? 900 })
  const failures = [], requests = [], sent = []
  const who = `${name} ${width}`
  let expected = []
  let down = false
  const allowed = (status, url) => expected.some((e) => e.status === status && url.includes(e.path))
  const fail = (msg) => { failures.push(msg); console.log(`FAIL [${who}] ${msg}`) }
  const check = (cond, msg) => { if (cond) console.log(`ok   [${who}] ${msg}`); else fail(msg); return !!cond }
  p.on('pageerror', (e) => fail(`page error: ${e}`))
  p.on('console', (m) => {
    if (m.type() !== 'error' || (down && m.text().includes('ERR_CONNECTION_REFUSED'))) return
    // The dev server's own reload socket closes when Back keeps a page in memory; the site opens no WebSocket.
    if (m.text().startsWith(`WebSocket connection to 'ws://${new URL(WEB).host}/?token=`) && m.text().includes('Back-Forward Cache')) return
    const status = Number(m.text().match(/status of (\d+)/)?.[1])  // Chrome repeats each failed request here
    if (!(status && allowed(status, m.location().url ?? ''))) fail(`console: ${m.text()} ${m.location().url ?? ''}`)
  })
  p.on('request', (r) => { if (r.url().startsWith(API)) { requests.push(`${r.method()} ${r.url().slice(API.length)}`); if (r.postData()) sent.push({ request: `${r.method()} ${r.url().slice(API.length)}`, body: r.postData() }) } })
  p.on('requestfailed', (r) => { if (r.failure()?.errorText !== 'net::ERR_ABORTED' && !down) fail(`request failed: ${r.url()} ${r.failure()?.errorText}`) })
  p.on('response', (r) => { if (r.status() >= 400 && !allowed(r.status(), r.url())) fail(`${r.request().method()} ${r.url()} -> ${r.status()}`) })

  // What the page still waits for. A request cut off by leaving its page never reports an end: it goes with that page.
  const waiting = new Set()
  let left = []
  p.on('request', (r) => { if (r.isNavigationRequest() && r.frame() === p.mainFrame()) left = [...waiting]; waiting.add(r) })
  for (const end of ['requestfinished', 'requestfailed']) p.on(end, (r) => waiting.delete(r))
  p.on('domcontentloaded', () => { for (const r of left) waiting.delete(r); left = [] })
  /** Nothing is open for 400 ms. */
  const idle = async () => {
    for (let start = Date.now(), quiet = Date.now(); Date.now() - quiet < 400; await sleep(25)) {
      if (waiting.size) quiet = Date.now()
      if (Date.now() - start > 15000) return fail(`the network never came to rest at ${await at()}: ${[...waiting].map((r) => `${r.method()} ${r.url().slice(0, 120)}`).join(', ')}`)
    }
  }
  const at = () => p.evaluate(() => location.pathname + location.search)
  const text = (sel = 'main') => p.evaluate((s) => (document.querySelector(s) ?? document.body).innerText, sel)
  const sideways = async (where) => {
    const wide = await p.evaluate(() => {
      const w = document.documentElement.clientWidth
      if (document.documentElement.scrollWidth <= w) return null
      const worst = [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > w + 1).slice(0, 3)
      return `${document.documentElement.scrollWidth} > ${w}: ${worst.map((e) => `${e.tagName.toLowerCase()}.${String(e.className?.baseVal ?? e.className).replaceAll(' ', '.')}`).join(', ')}`
    })
    if (wide) fail(`scrolls sideways at ${where}: ${wide}`)
  }
  const signIn = async (kind, email) => {
    const label = { staff: 'Nhân viên', seller: 'Người bán', buyer: 'Khách hàng' }[kind]
    await p.waitForSelector('main [role=tab]')
    await p.evaluate((l) => [...document.querySelectorAll('main [role=tab]')].find((t) => t.textContent.trim() === l).click(), label)
    await p.type('main input[type=email]', email)
    await p.type('main input[type=password]', PASSWORD)
    await p.click('main button[type=submit]')
    await p.waitForFunction(() => location.pathname !== '/dang-nhap', { timeout: 10000 }).catch(() => fail(`login as ${email} stayed on the login page`))
    await idle()
  }
  return {
    p, who, failures, requests, sent, fail, check, idle, at, text, sideways,
    /** Failed requests a step provokes on purpose: [{status, path}]. Reset with expect([]). */
    expect: (list) => { expected = list },
    async login(kind = 'staff', email = EMAIL[name]) {
      await p.goto(`${WEB}/dang-nhap`, { waitUntil: 'networkidle0' })
      await signIn(kind, email)
    },
    /** Sign in on the login page that is already open (the page sent the person there). */
    signIn: (kind = 'staff', email = EMAIL[name]) => signIn(kind, email),
    /** While `step` runs, what the page sends to the API finds no server. */
    async unreachable(step) {
      const stop = (r) => (r.url().startsWith(API) ? r.abort('connectionrefused') : r.continue())
      down = true
      await p.setRequestInterception(true); p.on('request', stop)
      try { await step() } finally { p.off('request', stop); await p.setRequestInterception(false); await sleep(200); down = false }
    },
    /** Two presses in the same moment, faster than the page can close the button. */
    async twice(label, scope) {
      const n = requests.length
      const hit = await p.evaluate((l, s) => { const b = [...document.querySelectorAll(`${s} button`)].find((e) => e.innerText.trim() === l); b?.click(); b?.click(); return !!b }, label, scope)
      if (!hit) fail(`nothing to press named "${label}"`)
      await sleep(200); await idle()
      return requests.slice(n).filter((r) => /^(POST|PUT|PATCH|DELETE)/.test(r))
    },
    /** After an action the focus stands on the result, and stays there once the lists have been read again. */
    async focusAt(selector, after) {
      const on = () => p.evaluate((s) => document.activeElement?.matches(s) ?? false, selector)
      const came = await p.waitForFunction((s) => document.activeElement?.matches(s), { timeout: 3500 }, selector).then(() => true, () => false)
      if (came) { await sleep(400); await idle() }
      const now = await p.evaluate(() => { const e = document.activeElement; return `${e.tagName.toLowerCase()}${e.id && `#${e.id}`} "${(e.innerText || '').slice(0, 40).replace(/\s+/g, ' ')}"` })
      check(came && await on(), `after ${after} the focus is on ${selector}${came && await on() ? '' : `, not on ${now}`}`)
    },
    /** The message of an action, at the top of the window in the staff area, where it covers no button of the page. */
    async said(words) {
      const top = await p.waitForFunction((w) => { const t = [...document.querySelectorAll('.toasts[role=status] .toast')].find((e) => e.innerText.trim() === w); return t && { at: t.getBoundingClientRect().top } }, { timeout: 3000 }, words).then((h) => h.jsonValue(), () => null)
      const seen = await p.$$eval('.toasts .toast', (x) => x.map((e) => e.innerText.trim()).join(' | '))
      check(top && top.at >= 0 && top.at < 200, `the message says "${words}" at the top${top ? ` (${Math.round(top.at)} px)` : `, seen: ${seen || 'nothing'}`}`)
    },
    /** Both buttons of the open dialog can be seen without scrolling, on a phone with its address bar (664 px) as well. */
    async buttonsInSight(what) {
      const was = p.viewport()
      if (was.width < 768) { await p.setViewport({ ...was, height: 664 }); await sleep(200) }
      const seen = await p.evaluate(() => [...document.querySelectorAll('dialog[open] .dialog-actions button')].map((b) => {
        const r = b.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)
        return { name: b.innerText.trim(), ok: !b.closest('.dialog-body') && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && (b.contains(top) || top === b), bottom: Math.round(r.bottom) }
      }))
      if (was.width < 768) { await p.setViewport(was); await sleep(200) }
      check(seen.length === 2 && seen.every((x) => x.ok), `${what}: both buttons are in sight without scrolling (${seen.map((x) => `${x.name} ${x.bottom}`).join(', ')})`)
    },
    /** While `step` runs, reading one of these API paths answers 500. */
    async failing(paths, step) {
      const hit = (r) => r.method() === 'GET' && paths.some((x) => r.url().slice(API.length).split('?')[0] === x)
      const stop = (r) => (hit(r) ? r.respond({ status: 500, headers: { 'access-control-allow-origin': WEB, 'access-control-allow-credentials': 'true' }, contentType: 'application/json', body: '{"error":{"code":"INTERNAL","message":"x","details":null}}' }) : r.continue())
      const before = expected
      expected = paths.map((path) => ({ status: 500, path }))
      await p.setRequestInterception(true); p.on('request', stop)
      try { await step() } finally { p.off('request', stop); await p.setRequestInterception(false); await sleep(200); expected = before }
    },
    /** Every photo in here is really drawn: an element `.thumb` with an image that has pixels. */
    photos: (scope) => p.waitForFunction((s) => { const t = [...document.querySelectorAll(`${s} .thumb`)]; return t.length > 0 && t.every((e) => { const i = e.querySelector('img'); return i?.complete && i.naturalWidth > 0 }) }, { timeout: 5000 }, scope).then(() => true, () => false),
    /** Type an address by hand. */
    async open(path) {
      await p.goto(WEB + path, { waitUntil: 'networkidle0' })
      await sideways(path)
    },
    /** Click the first visible button, link or tab whose text is (or starts with) `label`. */
    async click(label, scope = 'body') {
      const el = await p.evaluateHandle((l, s) => {
        const t = (e) => (e.getAttribute('aria-label') ?? e.innerText ?? '').replace(/\s+/g, ' ').replaceAll(' : ', ': ').trim()  // innerText breaks the line before a hidden word
        const all = [...document.querySelectorAll(`${s} :is(button,a,[role=tab],summary)`)].filter((e) => e.getClientRects().length)
        return all.find((e) => t(e) === l) ?? all.find((e) => t(e).startsWith(l)) ?? null
      }, label, scope)
      if (!el.asElement()) { fail(`nothing to click named "${label}" at ${await at()}`); return false }
      await el.click(); await sleep(150); await idle(); await sideways(`${await at()} after "${label}"`)
      return true
    },
    /** Type into the box with this label (or this selector), replacing what is there. */
    async fill(label, value, scope = 'body') {
      const el = await p.evaluateHandle((l, s) => [...document.querySelectorAll(`${s} :is(input,textarea)`)].find((e) => e.getClientRects().length
        && (e.matches(`#${CSS.escape(l)}`) || [...(e.labels ?? [])].some((x) => x.innerText.trim().startsWith(l)) || (e.getAttribute('aria-label') ?? '').startsWith(l))) ?? null, label, scope)
      if (!el.asElement()) { fail(`no box named "${label}" at ${await at()}`); return false }
      await el.evaluate((e) => { e.focus(); e.select() })
      await p.keyboard.press('Backspace')
      await el.type(value)
      return true
    },
    /** The scope of the smallest `item` that holds `words` (a number must end there), looked for on every page of the list. */
    async card(words, item = 'main li.refund-row') {
      for (let n = 0; n < 20; n++) {
        const id = await p.evaluate((w, sel) => {
          const holds = (t) => { const i = t.indexOf(w); return i >= 0 && !(/\d$/.test(w) && /\d/.test(t[i + w.length] ?? '')) }
          const hits = [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length && holds(e.innerText.replace(/\s+/g, ' ')))
          const e = hits.sort((a, b) => a.innerText.length - b.innerText.length)[0]
          if (!e) return null
          document.querySelectorAll('[data-qa]').forEach((x) => x.removeAttribute('data-qa'))
          e.setAttribute('data-qa', 'card')
          return '[data-qa=card]'
        }, words, item)
        if (id) return id
        const next = await p.$$eval('main button', (b) => { const x = b.find((e) => e.innerText.trim() === 'Trang sau' && !e.disabled); x?.click(); return !!x })
        if (!next) break
        await sleep(150); await idle()
      }
      fail(`nothing in the list holds "${words}" at ${await at()}`)
      return null
    },
    /** Choose in the list box with this label the option whose text holds `words`. */
    async pick(label, words, scope = 'main') {
      const value = await p.evaluate((l, w, s) => {
        const e = [...document.querySelectorAll(`${s} select`)].find((x) => x.getClientRects().length && ([...(x.labels ?? [])].some((y) => y.innerText.trim().startsWith(l)) || (x.getAttribute('aria-label') ?? '').startsWith(l)))
        const o = e && [...e.options].find((x) => x.text.includes(w))
        if (!o) return null
        document.querySelectorAll('[data-qa-pick]').forEach((x) => x.removeAttribute('data-qa-pick'))
        e.setAttribute('data-qa-pick', '')
        return o.value
      }, label, words, scope)
      if (value === null) { fail(`no choice "${words}" in the list box "${label}" at ${await at()}`); return false }
      await p.select('[data-qa-pick]', value); await sleep(150); await idle()
      return true
    },
    /** Choose the radio, or press the button, whose text holds (for a button: starts with) `label`. */
    async choose(label, scope = 'body') {
      const done = await p.evaluate((l, s) => {
        const e = [...document.querySelectorAll(`${s} label`)].find((x) => x.getClientRects().length && x.innerText.replace(/\s+/g, ' ').includes(l) && x.querySelector('input'))
        if (e) e.querySelector('input').click()
        return !!e
      }, label, scope)
      if (!done) return this.click(label, scope)
      await sleep(100)
      return true
    },
    /** A date (yyyy-mm-dd) typed on the keyboard, digit by digit, in the order this browser shows the parts. Returns what the box holds. */
    async typeDay(label, iso, scope = 'main') {
      const e = (await p.evaluateHandle((l, s) => [...document.querySelectorAll(`${s} input[type=date]`)].find((x) => [...(x.labels ?? [])].some((y) => y.innerText.trim().startsWith(l))) ?? null, label, scope)).asElement()
      if (!e) { fail(`no date box "${label}" at ${await at()}`); return null }
      const parts = await p.evaluate(() => new Intl.DateTimeFormat(navigator.language).formatToParts(new Date()).map((x) => x.type).filter((t) => t !== 'literal'))
      const [year, month, day] = iso.split('-')
      await e.focus()
      await p.keyboard.type(parts.map((t) => ({ year, month, day })[t]).join(''), { delay: 60 })
      await p.keyboard.press('Enter')  // while a date is typed the page waits: Enter or leaving the box applies it
      await idle()
      return e.evaluate((x) => x.value)
    },
    async shot(file) {
      if (!SHOTS) return
      mkdirSync(SHOTS, { recursive: true })
      await p.screenshot({ path: join(SHOTS, `${file}-${name}-${width}.png`), fullPage: true })
    },
    close: () => context.close(),
  }
}

/** Fields without a label, small text, weak contrast and nameless buttons in what is on screen now. */
export function audit(p, scope = 'main') {
  return p.evaluate((scope) => {
    const found = []
    const seen = (e) => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'
    const name = (e) => `${e.tagName.toLowerCase()} "${(e.innerText || e.getAttribute('aria-label') || '').slice(0, 40).replace(/\s+/g, ' ')}"`
    const rgb = (c) => (c.match(/[\d.]+/g) ?? []).map(Number)
    const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) }
    const behind = (e) => { for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x); if (s.backgroundImage !== 'none') return null; const c = rgb(s.backgroundColor); if (c.length === 3 || c[3] === 1) return c; if (c[3] > 0) return null } return [255, 255, 255] }
    for (const root of document.querySelectorAll(scope)) {
      for (const e of root.querySelectorAll('input,select,textarea')) if (seen(e) && e.type !== 'hidden' && !e.labels?.length && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby')) found.push(`field without a label: ${e.outerHTML.slice(0, 80)}`)
      for (const e of root.querySelectorAll('button,a[href]')) if (seen(e) && !e.innerText.trim() && !e.getAttribute('aria-label') && !e.querySelector('img[alt]:not([alt=""]),title')) found.push(`button or link without a name: ${e.outerHTML.slice(0, 80)}`)
      for (const e of root.querySelectorAll('*')) {
        if (!seen(e) || e.closest('svg,[aria-hidden=true],:disabled') || ![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue
        const s = getComputedStyle(e), bg = behind(e), fg = rgb(s.color)
        if (!bg || (fg.length === 4 && fg[3] < 1)) continue
        const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x), ratio = (a + 0.05) / (b + 0.05)
        const big = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.66 && Number(s.fontWeight) >= 700)
        if (ratio < (big ? 3 : 4.5)) found.push(`contrast ${ratio.toFixed(2)}: ${name(e)}`)
        // Staff read all day: 15 px in /admin. Allowed smaller there: chart labels, count badges, codes and ids in <code>.
        const least = e.closest('.admin') && !e.matches('.chart *, .chart-tip, .chart-tip *, .badge, code') ? 15 : 12
        if (parseFloat(s.fontSize) < least) found.push(`text of ${s.fontSize}: ${name(e)}`)
      }
    }
    return [...new Set(found)]
  }, scope)
}

/** Press Tab `times` times: what gets the focus, and whether it can be seen. */
export async function tabOrder(p, times) {
  const out = []
  for (let i = 0; i < times; i++) {
    await p.keyboard.press('Tab')
    out.push(await p.evaluate(() => {
      const e = document.activeElement, s = getComputedStyle(e)
      const visible = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none'
      return { tag: e.tagName, name: (e.getAttribute('aria-label') || e.innerText || e.id || '').replace(/\s+/g, ' ').trim().slice(0, 60), inAdmin: !!e.closest('.admin'), visible }
    }))
  }
  return out
}

export function finish(people) {
  const all = people.flatMap((x) => x.failures.map((f) => `[${x.who}] ${f}`))
  console.log(all.length ? `\n${all.length} FAILURES\n${all.join('\n')}` : '\nALL CHECKS PASSED')
  process.exitCode = all.length ? 1 : 0
}
