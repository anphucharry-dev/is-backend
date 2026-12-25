/** Puts the keyboard and the screen reader on this element, also when it is only text or stands in a closed <details>. */
export function focusOn(el: HTMLElement) {
  if (!el.hasAttribute('tabindex')) el.tabIndex = -1
  for (let box = el.closest('details'); box; box = box.parentElement?.closest('details') ?? null) box.open = true
  el.focus()
}

/** After an action its button is often gone and the focus would fall to the start of the page. Goes to the first of these
 *  places (CSS selectors) that is on the page, once it has been drawn; a page that is still loading gets three seconds. */
export function focusResult(...places: string[]) {
  const until = Date.now() + 3000
  const look = () => {
    const el = places.map((p) => document.querySelector<HTMLElement>(p)).find(Boolean)
    if (el) focusOn(el)
    else if (Date.now() < until) setTimeout(look, 50)
  }
  setTimeout(look, 50)
}

/** For a link to a place on this page: the address, and with it the way back, stays as it is. */
export function jump(e: { preventDefault: () => void; currentTarget: HTMLAnchorElement }) {
  e.preventDefault()
  const el = document.querySelector<HTMLElement>(e.currentTarget.getAttribute('href') ?? '')
  if (el) focusOn(el)
}
