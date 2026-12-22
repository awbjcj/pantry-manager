import { expect, test, type Page } from '@playwright/test'
import type { WorkspaceState } from '../../src/types'
import { w, type WorkspaceKey } from '../../src/workspace-copy'
import catalog from '../../../app/kitchen_commands.json' with { type: 'json' }
import examples from '../kitchen-examples.json' with { type: 'json' }

async function mockKitchen(page: Page, options: { language?: string; hosted?: boolean; billing?: boolean; tier?: string; role?: string; name?: string; householdName?: string } = {}) {
  const account = {
    membershipVersion: 'first',
    user: { telegramId: 1, name: options.name ?? 'Alex Chen', role: options.role ?? 'owner', language: options.language ?? 'en', timeZone: 'America/New_York', digestHour: 8, provider: 'gemini' },
    household: { name: options.householdName ?? 'The Chen kitchen', members: 2, seatCap: 2 },
    plan: { tier: options.tier ?? 'free', status: 'active', periodEnd: '2026-11-01T08:00:00', renews: true, canManage: true },
    quota: { receiptsUsed: 3, receiptsLimit: 5, actionsUsed: 18, actionsLimit: 30 },
    plans: [
      { code: 'free', title: 'Free', stars: 0, kind: 'tier', receipts: 5, actions: 30, seats: 2 },
      { code: 'family_monthly', title: 'Family plan', stars: 500, kind: 'subscription', receipts: 100, actions: 300, seats: 10 },
      { code: 'topup_receipts_50', title: '+50 receipts', stars: 250, kind: 'topup', receipts: 50, actions: 0, seats: null },
      { code: 'topup_actions_150', title: '+150 AI actions', stars: 250, kind: 'topup', receipts: 0, actions: 150, seats: null },
    ],
    availableProviders: ['gemini', 'openai'], billingEnabled: options.billing ?? true, hostedFeaturesEnabled: options.hosted ?? true,
  }
  const audiences = account.hostedFeaturesEnabled ? ['any', 'hosted', account.user.role] : ['any']
  const availableActions = Object.entries(catalog.actions)
    .filter(([name, spec]) => (!('audience' in spec) || audiences.includes(spec.audience)) && (name !== 'buy' || account.billingEnabled))
    .map(([name]) => name)
  const state: WorkspaceState = { id: 'preview', busy: false, cards: [], notices: [], error: null, registered: true, hostedFeaturesEnabled: account.hostedFeaturesEnabled, availableActions }
  const actions: Record<string, unknown>[] = []
  await page.route('https://telegram.org/**', route => route.fulfill({ body: '' }))
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/account') {
      if (route.request().method() === 'PATCH') {
        const payload = route.request().postDataJSON()
        Object.assign(account.user, { language: payload.language, timeZone: payload.timeZone, digestHour: payload.digestHour, provider: payload.provider })
        account.household.name = payload.householdName
      }
      await route.fulfill({ json: account })
    } else if (path === '/api/workspace/actions') {
      const body = route.request().postDataJSON()
      actions.push(body)
      state.cards.push({ id: state.cards.length + 1, text: `Result for ${body.command}: food #12`, buttons: [], reply: false, document: null })
      // The acknowledgement only includes the workspace snapshot. GET owns the menu.
      const { id, busy, cards, notices, error } = state
      await route.fulfill({ status: 202, json: { id, busy, cards, notices, error } })
    } else if (path === '/api/workspace') {
      await route.fulfill({ json: state.registered ? state : { ...state, availableActions: ['join', 'start'] } })
    } else {
      await route.fulfill({ status: 404, json: { error: 'Unknown test endpoint' } })
    }
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  return { account, state, actions }
}

async function openKitchen(page: Page) {
  await page.getByRole('navigation').getByRole('button', { name: 'Kitchen', exact: true }).click()
  await expect(page.locator('.workspace-submit')).toBeEnabled()
}

async function expectReadableLayout(page: Page) {
  const issues = await page.evaluate(() => {
    const overflow = Array.from(document.querySelectorAll<HTMLElement>('main *, .bottom-nav *, .sheet *'))
      .filter(element => element.getClientRects().length && !element.closest('.visually-hidden, .workspace-action > legend, svg') && element.tagName !== 'INPUT')
      .filter(element => {
        const box = element.getBoundingClientRect()
        return box.left < -1 || box.right > innerWidth + 1 || element.scrollWidth > element.clientWidth + 1
      }).map(element => `${element.tagName}.${element.className}: ${element.textContent?.slice(0, 80)}`)
    const splitWords: string[] = []
    const labels = document.querySelectorAll('.brand > span, .quick-card strong, .quick-card small, .home-secondary strong, .plan-band-copy, .subscription-row strong, .subscription-row b, .workspace-categories button span, .workspace-feature-grid button span, .workspace-selected h3, .workspace-submit span, .workspace-results-heading, .plan-option-head, .plan-badge, .form-actions button, .bottom-nav button span, .row-action')
    for (const label of labels) {
      if (!label.getClientRects().length) continue
      const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT)
      while (walker.nextNode()) {
        const node = walker.currentNode
        // CJK may break between characters; Latin words should keep their letters together.
        for (const match of (node.textContent ?? '').matchAll(/[\p{Script=Latin}\p{Number}]+/gu)) {
          const range = document.createRange()
          range.setStart(node, match.index!)
          range.setEnd(node, match.index! + match[0].length)
          const lines = new Set(Array.from(range.getClientRects()).filter(rect => rect.width > 0).map(rect => Math.round(rect.top)))
          if (lines.size > 1) splitWords.push(match[0])
        }
      }
    }
    const wrappedBadges = Array.from(document.querySelectorAll<HTMLElement>('.plan-badge, .bottom-nav button span, .history-count')).filter(element => {
      const range = document.createRange()
      range.selectNodeContents(element)
      return new Set(Array.from(range.getClientRects()).map(rect => Math.round(rect.top))).size > 1
    }).map(element => element.textContent)
    return { overflow, splitWords, wrappedBadges }
  })
  expect(issues).toEqual({ overflow: [], splitWords: [], wrappedBadges: [] })
}

test('everyday Home actions are visible above the navigation and lead to the right form', async ({ page }) => {
  await mockKitchen(page)
  const nav = await page.getByRole('navigation').boundingBox()
  for (const card of await page.locator('.quick-card').all()) {
    const box = await card.boundingBox()
    expect(box!.y + box!.height).toBeLessThan(nav!.y)
  }
  await page.getByRole('button', { name: 'Scan a receipt Add food from a photo' }).click()
  await expect(page.locator('input[type="file"]')).toBeVisible()
  await expect(page.locator('.workspace-submit')).toHaveText('Scan a receipt')
})

test('visible actions, additional actions, and category changes have correct selected states', async ({ page }) => {
  await mockKitchen(page)
  await openKitchen(page)
  const picker = page.getByRole('group', { name: 'What do you want to do?' })
  await expect(picker.getByRole('button', { name: 'Open pantry', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: 'More actions', exact: true }).click()
  await picker.getByRole('button', { name: 'Remind me later' }).click()
  await expect(page.getByLabel('Food number', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Days', { exact: true })).toBeVisible()
  await expect(page.locator('.workspace-submit')).toHaveText('Remind me later')
  await page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Meals', exact: true }).click()
  await expect(picker.getByRole('button', { name: 'Find recipes', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: 'More actions', exact: true })).toHaveAttribute('aria-expanded', 'false')
})

test('editing a confirmed mutation requires fresh confirmation and submits the updated value once', async ({ page }) => {
  const { actions } = await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('button', { name: 'More actions', exact: true }).click()
  await page.getByRole('group', { name: 'What do you want to do?' }).getByRole('button', { name: 'Mark as eaten' }).click()
  await page.getByLabel('Food number', { exact: true }).fill('12')
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Confirm this change?')).toBeVisible()
  expect(actions).toHaveLength(0)
  await page.getByLabel('Food number', { exact: true }).fill('13')
  await expect(page.getByText('Confirm this change?')).not.toBeVisible()
  await page.locator('.workspace-submit').click()
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for ate: food #12')).toBeVisible()
  expect(actions).toHaveLength(1)
  expect(actions[0]).toMatchObject({ kind: 'command', command: 'ate', text: '13' })
  await expect(page.getByRole('region', { name: 'Results' })).toBeFocused()
})

test('food ID lookup preserves the correction draft and earlier results remain accessible', async ({ page }) => {
  await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('button', { name: 'More actions', exact: true }).click()
  await page.getByRole('group', { name: 'What do you want to do?' }).getByRole('button', { name: 'Fix food details' }).click()
  await page.getByRole('textbox', { name: 'Details', exact: true }).fill('Expiry should be Friday')
  await page.getByRole('button', { name: 'Find a food number' }).click()
  await expect(page.getByRole('textbox', { name: 'Details', exact: true })).toHaveValue('Expiry should be Friday')
  await page.getByLabel('Food number', { exact: true }).fill('12')
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for correct: food #12')).toBeVisible()
  await expect(page.getByText('Result for pantry: food #12')).not.toBeVisible()
  await page.locator('.workspace-history summary').click()
  await expect(page.getByText('Result for pantry: food #12')).toBeVisible()
})

test('reselecting the current action or category preserves the form draft', async ({ page }) => {
  await mockKitchen(page)
  await openKitchen(page)
  const picker = page.getByRole('group', { name: 'What do you want to do?' })
  await picker.getByRole('button', { name: 'Add food', exact: true }).click()
  const draft = page.locator('.workspace-fields textarea')
  await draft.fill('Milk, 2 bottles')
  await picker.getByRole('button', { name: 'Add food', exact: true }).click()
  await page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Pantry', exact: true }).click()
  await expect(draft).toHaveValue('Milk, 2 bottles')
})

test('a correction reply draft survives a newer result moving its card into history', async ({ page }) => {
  const { state } = await mockKitchen(page)
  state.cards.push({ id: 1, text: 'Correct these details', buttons: [], reply: true, document: null })
  await openKitchen(page)
  await page.getByRole('textbox', { name: 'What should I fix?' }).fill('Keep this correction')
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for pantry: food #12')).toBeVisible()
  await page.locator('.workspace-history summary').click()
  await expect(page.getByRole('textbox', { name: 'What should I fix?' })).toHaveValue('Keep this correction')
})

test('busy jobs disable action controls and completion moves focus to activity', async ({ page }) => {
  const { state } = await mockKitchen(page)
  await openKitchen(page)
  let accountReads = 0
  await page.route('**/api/account', route => { accountReads++; return route.fallback() })
  await page.route('**/api/workspace/actions', async route => {
    state.busy = true
    await route.fulfill({ json: state })
  })
  await page.locator('.workspace-submit').click()
  await expect(page.locator('.workspace-submit')).toBeDisabled()
  await expect(page.getByRole('group', { name: 'What do you want to do?' }).getByRole('button', { name: 'Scan a receipt', exact: true })).toBeDisabled()
  state.cards.push({ id: 1, text: 'Finished pantry update', buttons: [], reply: false, document: null })
  state.busy = false
  await expect(page.getByText('Finished pantry update')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Results' })).toBeFocused()
  await expect(page.locator('.workspace-submit')).toBeEnabled()
  await expect.poll(() => accountReads).toBe(1)
})

test('leaving during submission still refreshes the account on return to Kitchen', async ({ page }) => {
  const { account, state } = await mockKitchen(page)
  await openKitchen(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/workspace/actions', async route => {
    await pending
    await route.fulfill({ json: { ...state, busy: true } })
  })
  const started = page.waitForRequest('**/api/workspace/actions')
  await page.locator('.workspace-submit').click()
  await started
  const nav = page.getByRole('navigation')
  await nav.getByRole('button', { name: 'Home', exact: true }).click()
  const accepted = page.waitForResponse('**/api/workspace/actions')
  release()
  await (await accepted).finished()
  account.household.members = 1
  await openKitchen(page)
  await nav.getByRole('button', { name: 'Home', exact: true }).click()
  await expect(page.getByText('1 household member', { exact: true })).toBeVisible()
})

test('losing household membership clears the prior account and allows joining again', async ({ page }) => {
  const { state, actions } = await mockKitchen(page, { role: 'member' })
  await openKitchen(page)
  state.registered = false
  await page.route('**/api/account', route => state.registered ? route.fallback() : route.fulfill({ status: 401, json: {} }))
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByText('Set up your own pantry or use an invite to join a household.')).toBeVisible()
  await expect(page.getByRole('navigation')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Account · Alex Chen' })).toHaveCount(0)
  await page.locator('.workspace-categories').getByRole('button', { name: 'Household' }).click()
  await expect(page.locator('.workspace-feature-picker button')).toHaveText(['Join a household'])
  await page.getByLabel('Invite code').fill('  sample-code  ')
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for join: food #12')).toBeVisible()
  expect(actions).toMatchObject([{ kind: 'command', command: 'join', text: 'sample-code' }])
  state.registered = true
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByRole('navigation')).toBeVisible()
  await expect(page.locator('.workspace-submit')).toHaveText('Open pantry')
})

test('changing households without an intervening logout resets pending changes and account details', async ({ page }) => {
  const { state, account, actions } = await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('button', { name: 'More actions', exact: true }).click()
  await page.getByRole('group', { name: 'What do you want to do?' }).getByRole('button', { name: 'Mark as eaten' }).click()
  await page.getByLabel('Food number', { exact: true }).fill('12')
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Confirm this change?')).toBeVisible()

  account.household.name = 'New pantry'
  state.id = 'new-workspace'
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByText('Confirm this change?')).not.toBeVisible()
  await expect(page.locator('.workspace-submit')).toHaveText('Open pantry')
  expect(actions).toHaveLength(0)
  await page.getByRole('navigation').getByRole('button', { name: 'Home' }).click()
  await expect(page.getByText('New pantry')).toBeVisible()
})

test('the first Kitchen visit detects a household change since opening Home', async ({ page }) => {
  const { account, state } = await mockKitchen(page)
  account.membershipVersion = 'second'
  account.household.name = 'Current household'
  account.user.role = 'member'
  state.membershipVersion = 'second'
  await openKitchen(page)
  const nav = page.getByRole('navigation')
  await nav.getByRole('button', { name: 'Account', exact: true }).click()
  await expect(page.getByLabel('Household name')).toHaveValue('Current household')
  await expect(page.getByLabel('Household name')).toBeDisabled()
})

test('a failed household switch hides the old account and can be retried', async ({ page }) => {
  const { state, account } = await mockKitchen(page)
  await openKitchen(page)
  account.household.name = 'New pantry'
  account.user.role = 'member'
  state.id = 'different-household'
  await page.route('**/api/account', route => route.fulfill({ status: 503, json: {} }), { times: 1 })
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByText('Your account did not load. Try again.')).toBeVisible()
  await expect(page.getByRole('navigation')).toHaveCount(0)
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await page.getByRole('navigation').getByRole('button', { name: 'Account' }).click()
  await expect(page.getByLabel('Household name')).toHaveValue('New pantry')
  await expect(page.getByLabel('Household name')).toBeDisabled()
})

test('losing workspace access clears private results and disables stale actions', async ({ page }) => {
  const { state } = await mockKitchen(page)
  state.cards.push({ id: 1, text: 'Previous private result', buttons: [], reply: false, document: null })
  await openKitchen(page)
  await expect(page.getByText('Previous private result')).toBeVisible()
  await page.route('**/api/workspace', route => route.fulfill({ status: 401, json: {} }))
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('We couldn’t check your access')
  await expect(page.getByText('Previous private result')).toHaveCount(0)
  await expect(page.getByRole('navigation')).toHaveCount(0)
  await expect(page.locator('.workspace-submit')).toBeDisabled()
})

test('an older account read cannot overwrite a successfully saved household name', async ({ page }) => {
  const { account } = await mockKitchen(page)
  await openKitchen(page)
  const before = structuredClone(account)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/account', async route => {
    await pending
    await route.fulfill({ json: before })
  }, { times: 1 })
  const started = page.waitForRequest('**/api/account')
  await page.locator('.workspace-submit').click()
  await started
  const nav = page.getByRole('navigation')
  await nav.getByRole('button', { name: 'Account' }).click()
  await page.getByLabel('Household name').fill('Fresh kitchen')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Changes saved')).toBeVisible()
  const response = page.waitForResponse('**/api/account')
  release()
  await (await response).finished()
  await nav.getByRole('button', { name: 'Home' }).click()
  await expect(page.getByText('Fresh kitchen')).toBeVisible()
})

test('a delayed refresh cannot overwrite an action result', async ({ page }) => {
  const { state } = await mockKitchen(page)
  await openKitchen(page)
  const before = structuredClone(state)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/workspace', async route => {
    await pending
    await route.fulfill({ json: before })
  }, { times: 1 })
  const refresh = page.locator('.workspace-results-heading button')
  const started = page.waitForRequest('**/api/workspace')
  await refresh.click()
  await started
  await page.locator('.workspace-submit').click()
  const card = page.getByText('Result for pantry: food #12')
  await expect(card).toBeVisible()
  release()
  await expect(refresh).toBeEnabled()
  await expect(card).toBeVisible()
})

test('invalid receipt files are rejected beside the form without sending an upload', async ({ page }) => {
  await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('group', { name: 'What do you want to do?' }).getByRole('button', { name: 'Scan a receipt', exact: true }).click()
  let uploads = 0
  page.on('request', request => { if (request.url().endsWith('/api/workspace/photo')) uploads++ })
  await page.locator('input[type="file"]').setInputFiles({ name: 'receipt.txt', mimeType: 'text/plain', buffer: Buffer.from('Not an image') })
  await page.locator('.workspace-submit').click()
  await expect(page.getByRole('alert')).toContainText('Choose a JPEG or PNG photo')
  expect(uploads).toBe(0)
})

test('account edits can be discarded and fields are locked until a save finishes', async ({ page }) => {
  await mockKitchen(page)
  await page.getByRole('button', { name: 'Account · Alex Chen' }).click()
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeDisabled()
  await page.getByLabel('Household name').fill('New kitchen')
  await expect(page.getByText('You have unsaved changes.')).toBeVisible()
  await page.getByRole('button', { name: 'Discard changes' }).click()
  await expect(page.getByLabel('Household name')).toHaveValue('The Chen kitchen')
  await page.getByLabel('Household name').fill('New kitchen')
  let releaseSave!: () => void
  const saveGate = new Promise<void>(resolve => { releaseSave = resolve })
  await page.route('**/api/account', async route => {
    if (route.request().method() === 'PATCH') {
      await saveGate
      await route.fulfill({ json: {} })
    } else await route.fallback()
  })
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByLabel('Household name')).toBeDisabled()
  await expect(page.getByRole('combobox', { name: 'Language', exact: true })).toBeDisabled()
  releaseSave()
  await expect(page.getByText('Changes saved')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeDisabled()
  await expect(page.getByLabel('Household name')).toHaveValue('New kitchen')
})

test('an outdated account form is discarded before showing the current household', async ({ page }) => {
  const { account } = await mockKitchen(page)
  await page.getByRole('button', { name: 'Account · Alex Chen' }).click()
  await page.getByLabel('Household name').fill('Pending rename')
  account.membershipVersion = 'second'
  account.household.name = 'Current household'
  account.user.role = 'member'
  await page.route('**/api/account', route => route.request().method() === 'PATCH'
    ? route.fulfill({ status: 412, json: { error: 'membership changed' } })
    : route.fallback())
  const patch = page.waitForRequest(request => request.method() === 'PATCH')
  await page.getByRole('button', { name: 'Save changes' }).click()
  expect((await patch).headers()['x-membership-version']).toBe('first')
  await expect(page.getByLabel('Household name')).toHaveValue('Current household')
  await expect(page.getByLabel('Household name')).toBeDisabled()
  await expect(page.getByText('Changes saved')).toHaveCount(0)
})

test('revoked access during a save clears private account data', async ({ page }) => {
  const { state } = await mockKitchen(page)
  await page.getByRole('button', { name: 'Account · Alex Chen' }).click()
  await page.getByLabel('Household name').fill('Pending rename')
  state.registered = false
  await page.route('**/api/account', route => route.fulfill({ status: 401, json: {} }))
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Set up your own pantry or use an invite to join a household.')).toBeVisible()
  await expect(page.getByRole('navigation')).toHaveCount(0)
})

test('failed saves keep the draft and announce the error', async ({ page }) => {
  await mockKitchen(page)
  await page.getByRole('navigation').getByRole('button', { name: 'Account', exact: true }).click()
  await page.getByLabel('Household name').fill('Keep this draft')
  await page.route('**/api/account', route => route.request().method() === 'PATCH' ? route.fulfill({ status: 500, json: {} }) : route.fallback())
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByRole('alert')).toContainText('Could not save')
  await expect(page.getByLabel('Household name')).toHaveValue('Keep this draft')
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeEnabled()
})

test('a whitespace-only household name cannot be reported as saved', async ({ page }) => {
  const { account } = await mockKitchen(page)
  await page.getByRole('navigation').getByRole('button', { name: 'Account', exact: true }).click()
  const name = page.getByLabel('Household name')
  await name.fill('   ')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(name).toBeFocused()
  await expect(name).toHaveValue('   ')
  expect(account.household.name).toBe('The Chen kitchen')
})

test('an unavailable saved provider requires an explicit replacement even if only one remains', async ({ page }) => {
  const { account } = await mockKitchen(page)
  account.availableProviders = ['openai']
  await page.reload()
  await page.getByRole('navigation').getByRole('button', { name: 'Account', exact: true }).click()
  const provider = page.getByRole('combobox', { name: 'AI service' })
  await expect(provider).toHaveValue('')
  await page.getByLabel('Household name').fill('Our kitchen')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(provider).toBeFocused()
  expect(account.user.provider).toBe('gemini')
  await provider.selectOption('openai')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Changes saved')).toBeVisible()
  expect(account.user.provider).toBe('openai')
})

test('payment availability disables purchases while an existing Family plan can still be managed', async ({ page }) => {
  await mockKitchen(page, { billing: false, tier: 'family' })
  await page.getByRole('navigation').getByRole('button', { name: 'Plans', exact: true }).click()
  await expect(page.getByRole('button', { name: '+50 receipts' })).toBeDisabled()
  await page.getByRole('button', { name: 'Manage plan' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel renewal' })).toBeDisabled()
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Close' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await expect(page.getByRole('button', { name: 'Manage plan' })).toBeFocused()
})

test('a subscription cancellation uses the membership that opened the plan', async ({ page }) => {
  const { account } = await mockKitchen(page, { tier: 'family' })
  await page.getByRole('navigation').getByRole('button', { name: 'Plans' }).click()
  await page.getByRole('button', { name: 'Manage plan' }).click()
  account.membershipVersion = 'second'
  account.plan.tier = 'free'
  await page.route('**/api/subscription/cancel', route => route.fulfill({ status: 412, json: {} }))
  const cancellation = page.waitForRequest('**/api/subscription/cancel')
  await page.getByRole('button', { name: 'Cancel renewal' }).click()
  expect((await cancellation).headers()['x-membership-version']).toBe('first')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Get Family plan' })).toBeVisible()
})

test('a failed account load can be retried and navigation announces the next heading', async ({ page }) => {
  await mockKitchen(page)
  let offline = true
  await page.route('**/api/account', route => offline ? route.fulfill({ status: 503, json: {} }) : route.fallback())
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Your account did not load. Try again.' })).toBeVisible()
  offline = false
  await page.getByRole('button', { name: 'Refresh' }).click()
  const kitchen = page.getByRole('navigation').getByRole('button', { name: 'Kitchen' })
  await kitchen.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Kitchen', exact: true })).toBeFocused()
})

test('an HTML error page with status 200 leads to a retryable account error', async ({ page }) => {
  await mockKitchen(page)
  await page.route('**/api/account', route => route.fulfill({ contentType: 'text/html', body: '<h1>Temporary error</h1>' }))
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Your account did not load. Try again.' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Refresh' })).toBeEnabled()
})

test('checkout uses the current membership and refreshes the plan after payment', async ({ page }) => {
  const { account } = await mockKitchen(page)
  await page.evaluate(() => {
    Object.assign(window, { Telegram: { WebApp: {
      initData: 'test',
      openInvoice(url: string, done: (status: string) => void) {
        if (url === 'https://t.me/test-invoice') done('paid')
      },
    } } })
  })
  await page.route('**/api/checkout', route => {
    account.plan.tier = 'family'
    return route.fulfill({ json: { invoiceUrl: 'https://t.me/test-invoice' } })
  })
  await page.getByRole('navigation').getByRole('button', { name: 'Plans' }).click()
  const checkout = page.waitForRequest('**/api/checkout')
  await page.getByRole('button', { name: 'Get Family plan' }).click()
  const request = await checkout
  expect(request.headers()['x-membership-version']).toBe('first')
  expect(request.postDataJSON()).toEqual({ sku: 'family_monthly' })
  await expect(page.getByRole('button', { name: 'Manage plan' })).toBeVisible()
})

test('checkout outside Telegram explains how to pay and keeps the actual plan', async ({ page }) => {
  await mockKitchen(page)
  await page.getByRole('navigation').getByRole('button', { name: 'Plans', exact: true }).click()
  const upgrade = page.getByRole('button', { name: 'Get Family plan' })
  await upgrade.click()
  await expect(page.getByRole('alert')).toContainText('Open this mini app in Telegram')
  await expect(upgrade).toBeEnabled()
  await expect(page.locator('.plan-option').first()).toContainText('Current plan')
})

for (const role of ['owner', 'member']) {
  test(`household actions for a hosted ${role}`, async ({ page }) => {
    await mockKitchen(page, { role })
    await openKitchen(page)
    await page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Household', exact: true }).click()
    await page.getByRole('button', { name: 'More actions', exact: true }).click()
    const action = (name: string) => page.locator('.workspace-feature-picker').getByRole('button', { name, exact: true })
    await expect(action('Connect a Telegram group')).toHaveCount(role === 'owner' ? 1 : 0)
    await expect(action('Remove someone')).toHaveCount(role === 'owner' ? 1 : 0)
    await expect(action('Leave household')).toHaveCount(role === 'member' ? 1 : 0)
    await expect(action('Join a household')).toHaveCount(0)
  })
}

test('an owner losing authority during confirmation cannot submit the old draft', async ({ page }) => {
  const { state, actions } = await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Household' }).click()
  await page.getByRole('button', { name: 'More actions' }).click()
  await page.getByRole('button', { name: 'Remove someone' }).click()
  await page.getByLabel('Member ID', { exact: true }).fill('42')
  await page.locator('.workspace-submit').click()
  await expect(page.locator('.workspace-confirm')).toBeVisible()
  state.availableActions = ['pantry', 'household', 'leave', 'start']
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.locator('.workspace-submit')).toHaveText('Open pantry')
  await expect(page.locator('.workspace-confirm')).toHaveCount(0)
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for pantry: food #12')).toBeVisible()
  expect(actions).toMatchObject([{ kind: 'command', command: 'pantry', text: '' }])
})

for (const command of new Set(examples.map(example => example.command))) {
  test(`Kitchen form and chat parser agree on ${command}`, async ({ page }) => {
    const { actions } = await mockKitchen(page)
    await openKitchen(page)
    const group = catalog.actions[command as keyof typeof catalog.actions].group as WorkspaceKey
    await page.locator('.workspace-categories').getByRole('button', { name: w('en', group), exact: true }).click()
    const action = page.locator('.workspace-feature-picker').getByRole('button', { name: w('en', command as WorkspaceKey), exact: true })
    if (!await action.isVisible()) await page.getByRole('button', { name: 'More actions', exact: true }).click()
    await action.click()
    const fields = page.locator('.workspace-fields :is(input, textarea)')
    const submit = page.locator('.workspace-submit')
    let submitted = 0
    for (const example of examples.filter(item => item.command === command)) {
      await expect(fields).toHaveCount(example.fields.length)
      for (const [index, value] of example.fields.entries()) await fields.nth(index).fill(value)
      await submit.click()
      if (example.text === null) {
        await expect(page.locator('.workspace-fields :invalid, .workspace-controls .workspace-error').first()).toBeVisible()
        await expect(page.locator('.workspace-confirm')).toHaveCount(0)
        expect(actions).toHaveLength(submitted)
        continue
      }
      if (example.confirm) {
        await expect(page.locator('.workspace-confirm')).toContainText(example.text)
        expect(actions).toHaveLength(submitted)
        await submit.click()
      }
      await expect.poll(() => actions.length).toBe(++submitted)
      expect(actions.at(-1)).toMatchObject({ kind: 'command', command, text: example.text })
      await expect(submit).toBeEnabled()
    }
  })
}

test('local mode hides hosted features and member mode hides owner actions', async ({ page }) => {
  await mockKitchen(page, { hosted: false, role: 'member' })
  await expect(page.getByRole('navigation').getByRole('button', { name: 'Plans', exact: true })).not.toBeVisible()
  await openKitchen(page)
  await expect(page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Household', exact: true })).not.toBeVisible()
  await page.getByRole('navigation').getByRole('button', { name: 'Account', exact: true }).click()
  await expect(page.getByLabel('Household name')).toBeDisabled()
})

test('text, primary buttons, and input boundaries maintain contrast in both themes', async ({ page }) => {
  await mockKitchen(page)
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme })
    const contrasts = await page.evaluate(() => {
      const styles = getComputedStyle(document.documentElement)
      function luminance(token: string) {
        const hex = styles.getPropertyValue(token).trim().slice(1)
        const channels = [0, 2, 4].map(offset => parseInt(hex.slice(offset, offset + 2), 16) / 255)
          .map(channel => channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4)
        return channels[0] * .2126 + channels[1] * .7152 + channels[2] * .0722
      }
      return [
        ['--ink', '--bg', 4.5], ['--ink-soft', '--surface', 4.5],
        ['--muted', '--bg', 4.5], ['--muted', '--surface', 4.5],
        ['--green-dark', '--surface-soft', 4.5], ['--green-on', '--green', 4.5],
        ['--line-strong', '--surface-raised', 3],
      ].map(([foreground, background, minimum]) => {
        const a = luminance(foreground as string), b = luminance(background as string)
        return { foreground, background, minimum: minimum as number, ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05) }
      })
    })
    for (const contrast of contrasts) expect(contrast.ratio, `${colorScheme}: ${contrast.foreground}/${contrast.background}`).toBeGreaterThanOrEqual(contrast.minimum)
  }
})

for (const language of ['en', 'zh', 'fr', 'es']) {
  test(`localized ${language} controls keep words intact at compact and intermediate widths`, async ({ page }, testInfo) => {
    await mockKitchen(page, { language })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    for (const viewport of [{ width: 320, height: 812 }, { width: 425, height: 812 }, { width: 768, height: 1024 }]) {
      await page.setViewportSize(viewport)
      for (const tab of [0, 1, 2, 3]) {
        await page.locator('.bottom-nav button').nth(tab).click()
        if (tab === 1) {
          await expect(page.locator('.workspace-submit')).toBeEnabled()
          for (const category of [0, 1, 2, 3]) {
            await page.locator('.workspace-categories button').nth(category).click()
            await page.locator('.workspace-feature-picker > .disclosure-button').click()
            await expectReadableLayout(page)
          }
        }
        await expectReadableLayout(page)
      }
    }
    await page.setViewportSize({ width: 375, height: 812 })
    for (const [tab, name] of ['home', 'kitchen', 'plans', 'account'].entries()) {
      await page.locator('.bottom-nav button').nth(tab).click()
      if (tab === 1) await expect(page.locator('.workspace-submit')).toBeEnabled()
      await page.screenshot({ path: testInfo.outputPath(`${language}-${name}.png`), fullPage: true })
    }
  })

  test(`localized ${language} layouts support enlarged text, long content, and a landscape plan sheet`, async ({ page }, testInfo) => {
    const { state } = await mockKitchen(page, { language, tier: 'family', name: 'Alexandria'.repeat(7), householdName: 'Our extended family kitchen '.repeat(3) })
    state.cards.push({ id: 1, text: `https://example.com/${'receipt'.repeat(40)}\n${'VeryLongFoodName'.repeat(15)}`, buttons: [[{ text: 'Action'.repeat(20), action: 'test-action', url: null }]], reply: true, document: null })
    await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' })
    await page.evaluate(() => { document.documentElement.style.fontSize = '200%' })
    for (const viewport of [{ width: 320, height: 812 }, { width: 844, height: 390 }, { width: 1024, height: 768 }]) {
      await page.setViewportSize(viewport)
      for (const tab of [0, 1, 2, 3]) {
        await page.locator('.bottom-nav button').nth(tab).click()
        if (tab === 1) {
          await expect(page.locator('.workspace-card')).toBeVisible()
          for (const category of [0, 1, 2, 3]) {
            await page.locator('.workspace-categories button').nth(category).click()
            await page.locator('.workspace-feature-picker > .disclosure-button').click()
            await expectReadableLayout(page)
          }
          await page.locator('.workspace-categories button').nth(0).click()
          await page.locator('.workspace-feature-grid').first().getByRole('button').nth(1).click()
          await page.locator('input[type="file"]').setInputFiles({ name: `${'grocery-receipt'.repeat(12)}.png`, mimeType: 'image/png', buffer: Buffer.from('Mock image for layout only') })
        }
        await expectReadableLayout(page)
      }
      const lastControl = page.locator('.subscription-row')
      await lastControl.scrollIntoViewIfNeeded()
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
      expect((await lastControl.boundingBox())!.y + (await lastControl.boundingBox())!.height).toBeLessThan((await page.locator('.bottom-nav').boundingBox())!.y)
    }
    await page.setViewportSize({ width: 844, height: 390 })
    await page.locator('.bottom-nav button').nth(2).click()
    await page.locator('.plan-option.featured button').click()
    const sheet = page.getByRole('dialog')
    await expect(sheet).toBeVisible()
    expect((await sheet.boundingBox())!.y).toBeGreaterThanOrEqual(0)
    await expectReadableLayout(page)
    const cancel = sheet.locator('.cancel-button')
    await cancel.focus()
    const cancelBox = (await cancel.boundingBox())!
    expect(cancelBox.y).toBeGreaterThanOrEqual(0)
    expect(cancelBox.y + cancelBox.height).toBeLessThanOrEqual(390)
    await page.screenshot({ path: testInfo.outputPath(`${language}-landscape-sheet.png`) })
  })

  test(`responsive ${language} screens have no horizontal overflow in light and dark themes`, async ({ page }) => {
    await mockKitchen(page, { language })
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
      for (const viewport of [{ width: 375, height: 812 }, { width: 844, height: 390 }, { width: 1280, height: 900 }]) {
        await page.setViewportSize(viewport)
        for (const tab of ['home', 'kitchen', 'plans', 'account']) {
          await page.locator(`.bottom-nav button`).nth(['home', 'kitchen', 'plans', 'account'].indexOf(tab)).click()
          await expectReadableLayout(page)
          const buttons = page.locator('.bottom-nav button')
          for (const button of await buttons.all()) {
            const box = await button.boundingBox()
            expect(box!.height).toBeGreaterThanOrEqual(44)
            expect(box!.width).toBeGreaterThanOrEqual(44)
          }
        }
      }
    }
  })
}

test('an incomplete Kitchen response leaves the user a working retry button', async ({ page }) => {
  await mockKitchen(page)
  let incomplete = true
  await page.route('**/api/workspace', route => incomplete ? route.fulfill({ json: {} }) : route.fallback())
  await page.getByRole('navigation').getByRole('button', { name: 'Kitchen', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('The connection dropped')
  await expect(page.locator('.workspace-submit')).toBeDisabled()
  incomplete = false
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.locator('.workspace-submit')).toBeEnabled()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('a successful account refresh clears a previous connection warning', async ({ page }) => {
  await mockKitchen(page)
  await openKitchen(page)
  let offline = true
  await page.route('**/api/account', route => offline ? route.fulfill({ status: 503, json: {} }) : route.fallback())
  const refresh = page.getByRole('button', { name: 'Refresh', exact: true })
  await refresh.click()
  await expect(page.getByRole('alert')).toContainText('Your account did not load')
  offline = false
  await refresh.click()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('an account draft keeps newer server settings for fields the user has not edited', async ({ page }) => {
  const { account } = await mockKitchen(page)
  await openKitchen(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/account', async route => {
    await pending
    await route.fulfill({ json: account })
  }, { times: 1 })
  const started = page.waitForRequest('**/api/account')
  await page.locator('.workspace-submit').click()
  await started
  await page.getByRole('navigation').getByRole('button', { name: 'Account', exact: true }).click()
  const name = page.getByLabel('Household name')
  await name.fill('Draft name')
  account.user.digestHour = 12
  release()
  await expect(page.getByRole('combobox', { name: 'Reminder time' })).toHaveValue('12')
  await expect(name).toHaveValue('Draft name')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Changes saved')).toBeVisible()
  expect(account.user.digestHour).toBe(12)
})

test('Remove someone uses the exact member ID from the household list', async ({ page }) => {
  const { actions } = await mockKitchen(page)
  await openKitchen(page)
  await page.getByRole('group', { name: 'Kitchen categories' }).getByRole('button', { name: 'Household', exact: true }).click()
  await page.getByRole('button', { name: 'More actions', exact: true }).click()
  await page.getByRole('button', { name: 'Remove someone', exact: true }).click()
  const memberId = '2305843009213693959'
  await page.getByLabel('Member ID', { exact: true }).fill(memberId, { timeout: 5000 })
  await page.locator('.workspace-submit').click()
  await expect(page.locator('.workspace-confirm')).toContainText(memberId)
  expect(actions).toHaveLength(0)
  await page.locator('.workspace-submit').click()
  await expect(page.getByText('Result for remove: food #12')).toBeVisible()
  expect(actions).toMatchObject([{ kind: 'command', command: 'remove', text: memberId }])
})
