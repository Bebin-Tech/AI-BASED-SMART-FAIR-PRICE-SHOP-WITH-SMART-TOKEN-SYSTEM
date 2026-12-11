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

test('government publication alert opens the matching month for manual review', async ({ page }) => {
  const mutations = []
  await page.route('**/api/v1/**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path.includes('/transparency') && request.method() !== 'GET') mutations.push(path)
    const data = {
      '/api/v1/auth/refresh': { access_token: 'government-test-token' },
      '/api/v1/auth/me': { id: 'government', role: 'GOVERNMENT_ADMIN', shop_ids: [] },
      '/api/v1/notifications/unread-count': { count: 1 },
      '/api/v1/notifications': { items: [{ id: 'alert', kind: 'publication_eligible',
        target_id: 'af05ab8d-a7cf-48c5-8305-000000202611',
        created_at: '2026-12-01T03:00:00Z', read_at: null }], has_more: false },
    }
    return Object.hasOwn(data, path) ? route.fulfill({ json: data[path] }) : route.fulfill({ status: 404 })
  })
  await page.goto('/portal/government/notifications')
  await expect(page.getByRole('heading', { name: 'Monthly public statistics are ready for review' })).toBeVisible()
  await page.getByRole('link', { name: 'View record' }).click()
  await expect(page).toHaveURL(/\/transparency\?month=2026-11$/)
  await expect(page.locator('#publication-month')).toHaveValue('2026-11')
  expect(mutations).toEqual([])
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
  await page.getByLabel('Subject').fill(subject)
  await page.getByLabel('Describe the issue').fill('Rice wheat sugar out of stock commodity shortage.')
  await page.getByRole('button', { name: 'Submit complaint' }).click()
  await expect(page.getByRole('heading', { name: subject })).toBeVisible()
  const adminContext = await browser.newContext({ baseURL })
  try {
    const admin = await adminContext.newPage()
    await admin.goto('/portal/shop-admin/complaints')
    await signIn(admin, live.admin)
    await admin.getByLabel('Overdue escalations only').check()
    await expect(admin.getByRole('link', { name: 'Overdue test complaint' })).toBeVisible()
    await expect(admin.getByRole('link', { name: subject })).toHaveCount(0)
    await admin.getByLabel('Overdue escalations only').uncheck()
    await admin.getByRole('link', { name: subject }).click()
    await expect(admin.getByRole('heading', { name: subject, exact: true })).toBeVisible()
    await expect(admin.getByText(/Original AI suggestion/)).toContainText(/stock/i)
    await admin.getByLabel('Override category').selectOption('SERVICE')
    const override = admin.waitForResponse(res => res.request().method() === 'POST' && res.url().endsWith('/category'))
    await admin.getByRole('button', { name: 'Save category' }).click()
    expect(await (await override).json()).toMatchObject({ category: 'SERVICE', suggested_category: 'STOCK' })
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
    await admin.getByRole('link', { name: 'Complaints', exact: true }).last().click()
    await admin.getByText('Resolution analytics', { exact: true }).click()
    await expect(admin.getByText(/1 resolved complaints/)).toBeVisible()
  } finally {
    await adminContext.close()
  }
})
