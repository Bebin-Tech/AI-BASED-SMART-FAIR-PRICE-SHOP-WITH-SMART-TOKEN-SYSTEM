import { expect, test } from '@playwright/test'

const live = JSON.parse(process.env.FPS_E2E_OPERATIONS_FIXTURE || 'null')
const shopId = '6a9be66a-f2b8-4aa5-97bf-3dbed07987e1'
const nav = page => page.getByRole('navigation', { name: 'Portal navigation' })

async function signIn(page, account, heading) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
}

test('shop staff see operational controls with the reduced customer view', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 })
  const shop = { id: shopId, name: 'Creekside Ration Shop', code: 'CS-01' }
  const queue = {
    shop_name: shop.name, waiting_count: 0, completed_count: 0, delayed_count: 0,
    serving: null, next: null, waiting: [],
  }
  await page.routeWebSocket('**/api/v1/ws/queues/shops/*', socket => {
    socket.onMessage(() => socket.send(JSON.stringify({ type: 'snapshot', queue })))
  })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    const data = {
      '/api/v1/auth/refresh': { access_token: 'staff-demo-token' },
      '/api/v1/auth/me': { role: 'SHOP_STAFF', shop_ids: [shopId] },
      '/api/v1/operator/shops': [shop],
      [`/api/v1/shops/${shopId}/dashboard`]: { shop, booking_count: 2, awaiting_arrival_count: 1 },
      [`/api/v1/shops/${shopId}/queue`]: queue,
      [`/api/v1/shops/${shopId}/customers`]: {
        items: url.searchParams.get('q') === 'No match' ? [] : [{
          id: 'customer-1', full_name: 'Asha Kumar', masked_card: '•••• 7821',
          last_booking_date: '2026-12-10', booking_count: 1,
        }],
        has_more: false,
      },
      [`/api/v1/shops/${shopId}/bookings`]: { items: [], has_more: false },
    }
    return Object.hasOwn(data, path) ? route.fulfill({ json: data[path] }) : route.fulfill({ status: 404 })
  })
  await page.goto('/portal/shop-staff')
  await expect(page.getByRole('heading', { name: 'Shop staff dashboard' })).toBeVisible()
  await expect(page.getByRole('heading', { name: shop.name })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Customer check-in' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Call next' })).toBeDisabled()
  await page.getByRole('button', { name: 'Service menu' }).click()
  await expect(nav(page).getByRole('link', { name: 'Manage slots' })).toHaveCount(0)

  await nav(page).getByRole('link', { name: 'Shop customers' }).click()
  await expect(page.getByRole('rowheader', { name: 'Asha Kumar' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: 'Contact and locality' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByLabel('Customer name or card ending').fill('No match')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByText('No shop customers match this search.')).toBeVisible()

  await page.goto('/portal/shop-admin')
  await expect(page.getByRole('heading', { name: 'Access restricted' })).toBeVisible()
})

test('live Phase 7 · admin and staff see different customer fields and operate the queue', async ({ page, browser, baseURL }) => {
  test.skip(!live, 'Requires an isolated PostgreSQL operations fixture')
  const staffContext = await browser.newContext({ baseURL })
  try {
    await signIn(page, live.admin, 'Shop admin dashboard')
    await expect(page.getByRole('heading', { name: live.first_name })).toBeVisible()
    await expect(nav(page).getByRole('link', { name: 'Manage slots' })).toBeVisible()
    await nav(page).getByRole('link', { name: 'Shop customers' }).click()
    await expect(page.getByText(live.alice, { exact: true })).toBeVisible()
    await expect(page.getByRole('rowheader', { name: 'Bob Phase Seven' })).toHaveCount(0)

    const staff = await staffContext.newPage()
    await signIn(staff, live.staff, 'Shop staff dashboard')
    await expect(nav(staff).getByRole('link', { name: 'Manage slots' })).toHaveCount(0)
    await nav(staff).getByRole('link', { name: 'Shop customers' }).click()
    await expect(staff.getByRole('rowheader', { name: 'Alice Phase Seven' })).toBeVisible()
    await expect(staff.getByText(live.alice, { exact: true })).toHaveCount(0)

    await nav(staff).getByRole('link', { name: 'Portal overview' }).click()
    await staff.getByLabel('QR image (PNG or JPEG)').setInputFiles({
      name: 'test-token.png', mimeType: 'image/png', buffer: Buffer.from(live.qr, 'base64'),
    })
    await staff.getByRole('button', { name: 'Verify QR token', exact: true }).click()
    await expect(staff.getByText('Token verified')).toBeVisible()
    await staff.getByRole('button', { name: 'Call next' }).click()
    await expect(staff.getByRole('heading', { name: 'Now serving' }).locator('..')).toContainText('OPSA-')
    await nav(staff).getByRole('link', { name: 'Shop bookings' }).click()
    await staff.getByLabel('Booking status').selectOption('NOW_SERVING')
    await expect(staff.getByRole('cell', { name: 'Alice Phase Seven' })).toBeVisible()
    await staff.getByLabel('Booking status').selectOption('CANCELLED')
    await expect(staff.getByText('No bookings match the selected filters.')).toBeVisible()
  } finally {
    await staffContext.close()
  }
})

test('live Phase 7 · selected shop stays scoped across dashboard navigation', async ({ page }) => {
  test.skip(!live, 'Requires an isolated PostgreSQL operations fixture')
  await signIn(page, live.multi, 'Shop staff dashboard')
  const selected = page.getByRole('combobox', { name: 'Assigned shop', exact: true })
  await expect(selected.getByRole('option', { name: new RegExp(live.second_name) })).toBeAttached()
  await selected.selectOption(live.second)
  await expect(page.getByRole('heading', { name: live.second_name })).toBeVisible()
  await nav(page).getByRole('link', { name: 'Shop customers' }).click()
  await expect(selected).toHaveValue(live.second)
  await expect(page.getByRole('rowheader', { name: 'Bob Phase Seven' })).toBeVisible()
  await expect(page.getByRole('rowheader', { name: 'Alice Phase Seven' })).toHaveCount(0)
  await nav(page).getByRole('link', { name: 'Shop bookings' }).click()
  await expect(page.getByRole('cell', { name: 'Bob Phase Seven' })).toBeVisible()
})
