import { test, expect, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'

async function serveConsole(page: Page) {
  const source = (file: string) => fileURLToPath(new URL(`../../../app/connection_admin.${file}`, import.meta.url))
  await page.route('**/admin/connections', route => route.fulfill({ path: source('html'), contentType: 'text/html' }))
  await page.route('**/admin/connections.js', route => route.fulfill({ path: source('js'), contentType: 'application/javascript' }))
  await page.route('**/admin/api/session', route => route.fulfill({ json: { csrfToken: 'fixture' } }))
}

test('owner setup exposes provider instructions and refresh preserves an open credential form', async ({ page }) => {
  await serveConsole(page)
  await page.route('**/admin/api/connections?*', route => route.fulfill({ json: {
    items: [{ id: 's', label: 'Family kitchen', provider: 'slack', state: 'awaiting_installation', enabled: false, revision: 1, credentialSource: 'managed' }], nextCursor: null,
  } }))
  await page.route('**/s/instructions', route => route.fulfill({ json: {
    webhookUrl: 'https://pantry.example/hooks/slack/s', oauthRedirectUrl: 'https://pantry.example/callback',
    manifest: { display_information: { name: 'Pantry Manager' } },
  } }))
  await page.goto('/admin/connections')
  await page.getByLabel('Owner sign-in code').fill('demo')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Connections', exact: true })).toBeFocused()
  await expect(page.getByRole('button', { name: 'Enable', exact: true })).toBeDisabled()
  const trigger = page.getByRole('button', { name: 'Setup instructions' })
  await trigger.focus()
  await page.keyboard.press('Enter')
  await expect(trigger).toBeFocused()
  await expect(trigger).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByLabel('Webhook URL')).toHaveValue('https://pantry.example/hooks/slack/s')
  await page.getByText('Change credentials', { exact: true }).click()
  const credential = page.locator('.credentials').getByLabel('App signing secret')
  await credential.fill('draft')
  await page.getByRole('button', { name: 'Refresh status' }).click()
  await expect(page.getByRole('status')).toHaveText('Connection status refreshed.')
  await expect(credential).toHaveValue('draft')
  await expect(trigger).toHaveAttribute('aria-expanded', 'true')
  await page.locator('#add-panel summary').click()
  await page.getByRole('combobox', { name: 'Messaging app' }).selectOption('whatsapp')
  await expect(page.getByLabel('WhatsApp business account ID')).toBeVisible()
  for (const width of [320, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 812 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByLabel('Owner sign-in code')).toBeFocused()
})

test('first-time setup opens the add form and takes the owner to the new connection', async ({ page }) => {
  await serveConsole(page)
  let created = false
  const connection = { id: 't', label: 'Family pantry', provider: 'telegram', enabled: false, state: 'unconfigured', revision: 1, credentialSource: 'managed' }
  await page.route('**/admin/api/connections?*', route => route.fulfill({ json: { items: created ? [connection] : [], nextCursor: null } }))
  await page.route('**/admin/api/connections', route => {
    expect(route.request().postDataJSON()).toMatchObject({provider: 'telegram', label: 'Family pantry', settings: {bootstrapUserId: '1234'}})
    created = true
    return route.fulfill({ status: 201, json: connection })
  })
  await page.goto('/admin/connections')
  await page.getByLabel('Owner sign-in code').fill('demo')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByLabel('Connection name').fill('Family pantry')
  await page.getByLabel('Your Telegram user ID').fill('1234')
  await page.getByLabel('Bot token from BotFather').fill('fixture')
  await page.getByRole('button', { name: 'Add connection', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Family pantry' })).toBeFocused()
  await page.getByRole('button', { name: 'Setup instructions' }).click()
  await expect(page.getByText(/Telegram uses polling/)).toBeVisible()
})
