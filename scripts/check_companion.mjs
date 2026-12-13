// Dependency-free unit checks for the companion script with a simulated DOM.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'

const source = readFileSync(new URL('../backend/app/companion.js', import.meta.url), 'utf8')
const button = { disabled: false }
const answer = { textContent: '' }
let submit
const form = {
  elements: { question: { value: 'How much did we save this period?' } },
  dataset: { snapshot: 'synthetic' },
  querySelector: selector => selector === 'button' ? button : null,
  addEventListener: (event, fn) => { if (event === 'submit') submit = fn }
}
const calls = []
let expired = false
const app = {
  document: { querySelector: selector => ({ '#answer': answer, '#question': form })[selector] },
  fetch: async (url, init) => {
    calls.push({url, init})
    if (url === '/api/auth/session') return {ok: true, json: async () => ({csrf: 'token'})}
    assert.equal(url, '/api/impact/ask')
    assert.equal(init.headers['X-CSRF-Token'], 'token')
    assert.equal(init.method, 'POST')
    assert.equal(JSON.parse(init.body).snapshot, 'synthetic')
    return {ok: !expired, json: async () => ({origin:'Demo',start:'Monday',end:'Sunday',answer:'4.20 kWh'})}
  }
}
vm.runInNewContext(source, app)
assert.equal(form.hidden, false)
let prevented = 0
const submitEvent = {preventDefault() { prevented++ }}
await submit(submitEvent)
assert.equal(answer.textContent, 'Demo · Monday to Sunday · 4.20 kWh')
expired = true
await submit(submitEvent)
assert.match(answer.textContent, /Refresh/)
assert.equal(button.disabled, false)
assert.equal(prevented, 2)
assert.equal(calls.length, 4)

const memory = new Map([['ww-calendar-year', '624']])
let leave, position
vm.runInNewContext(source, {
  document: { querySelector: selector => selector === '#selected' },
  URLSearchParams, location: {search:'?view=year', hash:'#resume'}, scrollY: 980,
  sessionStorage: {getItem:key => memory.get(key), setItem:(key,val)=>memory.set(key,val)},
  addEventListener:(name, fn) => { if (name === 'pagehide') leave = fn },
  scrollTo: (x,y) => {position=y}
})
assert.equal(position, 624)
leave()
assert.equal(memory.get('ww-calendar-year'), '980')
console.log('Question form, request scope, expiry, recovery and calendar scroll checks passed.')
