// Browser check: the left menu THEO CHẾ ĐỘ ĂN on the home page (bug: the diet items looped on /tim-kiem and the header
// cart / logo could not leave the page). For every diet item: one click = one history entry and a clean /tim-kiem,
// the shown count equals the API total for the saved diet/avoid list, then "Thêm vào giỏ" -> header cart opens
// /gio-hang with the item, logo opens /, and Back returns in one step. The buyer's cart is emptied after each item.
//
// Needs the backend on :8000 and Vite on :5173, a test buyer account, Chrome, and puppeteer-core:
//   cd <any scratch folder>; npm i puppeteer-core
//   $env:QA_EMAIL="..."; $env:QA_PASSWORD="..."; node C:\Projects\is-backend\scripts\browser_checks\diet_menu.mjs
// The login comes only from the environment: never put a password in this file.
import puppeteer from 'puppeteer-core'

const qa = { email: process.env.QA_EMAIL, password: process.env.QA_PASSWORD }
if (!qa.email || !qa.password) throw new Error('Set QA_EMAIL and QA_PASSWORD')
const API = 'http://localhost:8000', WEB = 'http://localhost:5173'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const p = await browser.newPage(); await p.setViewport({ width: 1440, height: 900 })
const errors = []; p.on('pageerror', (e) => errors.push(String(e))); p.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
await p.evaluateOnNewDocument(() => { window.__calls = { p: 0, r: 0 }; for (const k of ['pushState', 'replaceState']) { const o = history[k].bind(history); history[k] = (...a) => { window.__calls[k[0]]++; return o(...a) } } })
const idle = () => p.waitForNetworkIdle({ idleTime: 600, timeout: 15000 }).catch(() => {})
const at = () => p.evaluate(() => location.pathname + location.search)
const state = () => p.evaluate(() => ({ hist: history.length, calls: { ...window.__calls }, prefs: JSON.parse(localStorage.getItem('sanchay.prefs') ?? '{}') }))
await p.goto(WEB + '/dang-nhap', { waitUntil: 'networkidle0' })
await p.type('main input[type=email]', qa.email); await p.type('main input[type=password]', qa.password)
await Promise.all([p.click('main button[type=submit]'), idle()]); await sleep(400)
const token = await p.evaluate(() => localStorage.getItem('sanchay.buyer'))
const auth = { Authorization: `Bearer ${token}` }
const emptyCart = async () => { const c = await (await fetch(API + '/buyers/me/cart', { headers: auth })).json(); for (const l of c.shops.flatMap((s) => s.lines)) await fetch(API + `/buyers/me/cart/items/${l.product_id}`, { method: 'DELETE', headers: auth }) }
await emptyCart()
const clickMenu = (label) => p.evaluate((label) => { const t = [...document.querySelectorAll('.catmenu-row-title')].find((e) => e.textContent.trim() === label); t.closest('button').click(); return true }, label)
let ok = true; const check = (cond, msg) => { if (!cond) { ok = false; console.log('   FAIL', msg) } }

// The parent row only opens/closes the sub-list.
await p.goto(WEB + '/', { waitUntil: 'networkidle0' }); const s0 = await state()
await clickMenu('Thuần chay (Vegan)'); await sleep(600); const s1 = await state()
console.log(`Thuần chay (Vegan) [parent]: at ${await at()} history +${s1.hist - s0.hist}`); check((await at()) === '/' && s1.hist === s0.hist, 'parent row navigated')
await clickMenu('Thuần chay (Vegan)'); await sleep(300)

for (const [label, diet] of [['Tất cả thuần chay', 'VEGAN'], ['Chay trường (Không ngũ vị tân)', 'VEGAN'], ['Thuần chay thông thường', 'VEGAN'], ['Chay có sữa (Lacto)', 'NON_VEGAN'], ['Chay có trứng (Ovo)', 'NON_VEGAN'], ['Chay có trứng & sữa (Ovo-Lacto)', 'NON_VEGAN']]) {
  await p.goto(WEB + '/', { waitUntil: 'networkidle0' }); await sleep(300)
  const a = await state(); const t0 = Date.now()
  await clickMenu(label); await p.waitForFunction(() => location.pathname === '/tim-kiem', { timeout: 10000, polling: 10 }).catch(() => {}); const navMs = Date.now() - t0; await idle(); await sleep(500)
  const b = await state(); const url = await at()
  const query = new URLSearchParams({ diet: b.prefs.diet, page: '1', page_size: '30' }); for (const id of b.prefs.avoid ?? []) query.append('avoid', id)
  const apiTotal = (await (await fetch(`${API}/products/search?${query}`)).json()).total
  const shown = await p.evaluate(() => Number(document.querySelector('.results-head .muted')?.textContent.match(/\d+/)?.[0]))
  console.log(`${label}: ${url} URL in ${navMs}ms, history +${b.hist - a.hist}, push ${b.calls.p - a.calls.p} replace ${b.calls.r - a.calls.r}, diet ${b.prefs.diet} avoid [${b.prefs.avoid}], shown ${shown} = api ${apiTotal}`)
  check(url === '/tim-kiem', 'url not clean'); check(b.hist - a.hist === 1, 'history entries'); check(b.calls.r - a.calls.r <= 2, 'replace loop'); check(b.prefs.diet === diet, 'diet'); check(shown === apiTotal, 'filtered count')
  // Add to cart, header cart, Back, logo, Back
  await p.evaluate(() => [...document.querySelectorAll('main button')].find((x) => x.textContent.trim() === 'Thêm vào giỏ').click()); await idle(); await sleep(400)
  const h1 = (await state()).hist
  await p.click('a.cartlink'); await p.waitForFunction(() => location.pathname === '/gio-hang', { timeout: 5000 }).catch(() => {}); await idle(); await sleep(400)
  const lines = await p.$$eval('.cart-line', (l) => l.length); const cartUrl = await at()
  await p.goBack(); await sleep(700); const back1 = await at()
  await p.click('a.logo'); await p.waitForFunction(() => location.pathname === '/', { timeout: 5000 }).catch(() => {}); await sleep(500); const logoUrl = await at()
  await p.goBack(); await sleep(700); const back2 = await at(); const h2 = (await state()).hist
  console.log(`   header cart -> ${cartUrl} (${lines} line), Back -> ${back1}; logo -> ${logoUrl}, Back -> ${back2}; history +${h2 - h1} for 2 clicks`)
  check(cartUrl === '/gio-hang' && lines >= 1, 'header cart'); check(back1 === '/tim-kiem', 'back from cart'); check(logoUrl === '/', 'logo'); check(back2 === '/tim-kiem', 'back from home'); check(h2 - h1 === 1, 'extra history (cart push, Back, logo push replaces the forward entry)')
  await emptyCart()
}
console.log(ok ? 'ALL CHECKS PASSED' : 'SOME CHECKS FAILED', '| console errors', JSON.stringify(errors))
await p.evaluate(() => localStorage.removeItem('sanchay.prefs'))
await browser.close()
