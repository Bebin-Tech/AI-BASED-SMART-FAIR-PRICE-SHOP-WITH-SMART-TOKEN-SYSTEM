import { expect, test } from '@playwright/test'

const live = JSON.parse(process.env.FPS_E2E_ENGAGEMENT_FIXTURE || 'null')

async function signIn(page, account) {
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

test('mobile service navigation, inbox count, and language switching', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  let count = 1
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/read-all')) {
      count = 0
      return route.fulfill({ status: 204 })
    }
    const data = {
      '/api/v1/auth/refresh': { access_token: 'customer-test-token' },
      '/api/v1/auth/me': { id: 'customer', role: 'CUSTOMER', shop_ids: [] },
      '/api/v1/notifications/unread-count': { count },
      '/api/v1/notifications': { items: [{ id: 'alert', kind: 'booking_reminder', target_id: 'booking',
        created_at: '2026-12-10T08:00:00Z', read_at: count ? null : '2026-12-10T08:01:00Z' }], has_more: false },
    }
    return Object.hasOwn(data, path) ? route.fulfill({ json: data[path] }) : route.fulfill({ status: 404 })
  })
  await page.goto('/portal/customer')
  const menu = page.getByRole('button', { name: 'Service menu' })
  await menu.click()
  const nav = page.getByRole('navigation', { name: 'Portal navigation' })
  await nav.getByRole('link', { name: 'Notifications' }).click()
  await expect(menu).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByRole('heading', { name: 'Your collection slot starts within an hour' })).toBeVisible()
  await expect(page.getByRole('banner').getByRole('link', { name: /Notifications.*1/ })).toBeVisible()
  await page.getByRole('button', { name: 'Mark all as read' }).click()
  await expect(page.getByText('Unread', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await expect(page.getByRole('heading', { name: 'அறிவிப்புகள்', exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('live Phase 11 customer submits a complaint and receives the administrator response', async ({ page, browser, baseURL }) => {
  test.skip(!live, 'Requires isolated PostgreSQL complaint fixtures')
  const subject = 'Stock issue at the ration shop'
  const response = 'We have checked the stock record and resolved the issue.'
  await page.goto('/portal/customer/complaints/new')
  await signIn(page, live.customer)
  await page.getByLabel('Name, location or shop ID').fill(live.shop_name)
  const shop = page.getByLabel('Ration shop', { exact: true })
  await shop.selectOption({ label: await shop.getByRole('option', { name: new RegExp(live.shop_name) }).textContent() })
  await page.getByLabel('Category').selectOption('STOCK')
  await page.getByLabel('Subject').fill(subject)
  await page.getByLabel('Describe the issue').fill('Rice ran out before our collection slot.')
  await page.getByRole('button', { name: 'Submit complaint' }).click()
  await expect(page.getByRole('heading', { name: subject })).toBeVisible()
  const adminContext = await browser.newContext({ baseURL })
  try {
    const admin = await adminContext.newPage()
    await admin.goto('/portal/shop-admin/complaints')
    await signIn(admin, live.admin)
    await admin.getByRole('link', { name: subject }).click()
    await expect(admin.getByRole('heading', { name: subject, exact: true })).toBeVisible()
    const status = admin.locator('form').getByRole('combobox', { name: 'Complaint status' })
    await status.selectOption('RESOLVED')
    await admin.getByLabel('Response to customer').fill(response)
    await expect(status).toHaveValue('RESOLVED')
    const posted = admin.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/responses'))
    await admin.getByRole('button', { name: 'Save response' }).click()
    expect((await posted).postDataJSON()).toMatchObject({ status: 'RESOLVED' })
    await expect(admin.getByText(response)).toBeVisible()
    await page.getByRole('banner').getByRole('link', { name: /Notifications/ }).click()
    await expect(page.getByRole('heading', { name: 'An administrator updated your complaint' })).toBeVisible()
    await page.getByRole('link', { name: 'View record' }).click()
    await expect(page.getByText(response)).toBeVisible()
    await expect(page.getByText('Resolved', { exact: true })).toHaveCount(2)
  } finally {
    await adminContext.close()
  }
})
