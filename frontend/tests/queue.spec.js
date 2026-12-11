import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_E2E_QUEUE_FIXTURE || 'null')
const bookingId = '51a38741-18cb-4d13-9aa4-09cbacc8a401'

async function signIn(page, account) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

test('customer receives live queue changes on mobile without reloading', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  const base = { shop_name: 'Test shop', waiting_count: 1, completed_count: 0,
    delayed_count: 0, serving: null, next: null, own_token: null, position: null }
  await page.route('**/api/v1/**', route => {
    const pathname = new URL(route.request().url()).pathname
    if (pathname.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'test-token' } })
    if (pathname.endsWith('/auth/me')) return route.fulfill({ json: { role: 'CUSTOMER', shop_ids: [] } })
    return route.fulfill({ json: base })
  })

  let liveSocket
  let snapshots = base
  let connections = 0
  await page.routeWebSocket(`**/api/v1/ws/queues/bookings/${bookingId}`, socket => {
    liveSocket = socket
    socket.onMessage(token => {
      connections += 1
      expect(token).toBe('test-token')
      socket.send(JSON.stringify({ type: 'snapshot', queue: snapshots }))
    })
  })
  await page.goto(`/portal/customer/bookings/${bookingId}/queue`)
  await expect(page.getByText('Live updates connected')).toBeVisible()
  await expect(page.getByText('This token has not checked in.')).toBeVisible()
  const own = { token_number: 'TOKEN-002', status: 'WAITING', delayed: false }
  liveSocket.send(JSON.stringify({ type: 'snapshot', queue: { ...base, own_token: own, position: 1 } }))
  await expect(page.getByText('Your queue position')).toBeVisible()
  const serving = { ...own, status: 'NOW_SERVING' }
  snapshots = { ...base, own_token: serving, serving, waiting_count: 0 }
  liveSocket.send(JSON.stringify({ type: 'snapshot', queue: snapshots }))
  await expect(page.getByRole('heading', { name: 'Now serving', exact: true }).locator('..')).toContainText('TOKEN-002')
  liveSocket.close({ code: 1012 })
  await expect.poll(() => connections).toBe(2)
  await expect(page.getByText('Live updates connected')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('live Phase 6 · customer position and now-serving update as staff advance the queue', async ({ page, browser, baseURL }) => {
  test.skip(!fixture, 'Requires an isolated PostgreSQL queue fixture')
  const staffContext = await browser.newContext({ baseURL })
  try {
    const staff = await staffContext.newPage()
    await signIn(page, fixture.customer)
    await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
    await page.goto(`/portal/customer/bookings/${fixture.booking_id}/queue`)
    await expect(page.getByText('Live updates connected')).toBeVisible()
    await expect(page.getByText('Your queue position')).toContainText('2')

    await signIn(staff, fixture.staff)
    await staff.getByRole('navigation', { name: 'Portal navigation' }).getByRole('link', { name: 'Live queue' }).click()
    await staff.getByRole('combobox', { name: 'Assigned shop', exact: true }).selectOption(fixture.shop_id)
    await expect(staff.getByText('Live updates connected')).toBeVisible()
    const nowServing = page.getByRole('heading', { name: 'Now serving', exact: true }).locator('..')
    await staff.getByRole('button', { name: 'Call next' }).click()
    await expect(nowServing).toContainText(fixture.first)
    await expect(page.getByText('Your queue position')).toContainText('1')
    await expect(staff.getByRole('button', { name: 'Call next' })).toBeDisabled()

    await staff.getByRole('button', { name: 'Finish queue service' }).click()
    await expect(nowServing).toContainText('No token at the counter')
    await staff.getByRole('button', { name: 'Call next' }).click()
    await expect(nowServing).toContainText(fixture.second)
    await expect(page.getByText('Your queue position')).toHaveCount(0)

    await staff.getByRole('button', { name: 'Mark no show' }).click()
    await staff.getByRole('button', { name: 'Confirm no show' }).click()
    await expect(page.getByText('No show')).toBeVisible()
    await expect(nowServing).toContainText('No token at the counter')
  } finally {
    await staffContext.close()
  }
})
