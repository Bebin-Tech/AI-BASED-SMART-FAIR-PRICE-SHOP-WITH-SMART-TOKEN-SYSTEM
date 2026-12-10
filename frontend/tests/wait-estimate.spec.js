import { expect, test } from '@playwright/test'

const live = JSON.parse(process.env.FPS_E2E_WAIT_FIXTURE || 'null')
const booking = '9d030dad-660e-4cbb-8854-1de85ddd4246'

test('the customer sees a clearly labelled simulated estimate and congestion', async ({ page }) => {
  const queue = {
    shop_name: 'Test shop', position: 2, waiting_count: 2, completed_count: 0, delayed_count: 0,
    serving: null, next: null, own_token: { token_number: 'TEST-002', status: 'WAITING', delayed: false },
  }
  await page.routeWebSocket('**/api/v1/ws/queues/bookings/*', socket => {
    socket.onMessage(() => socket.send(JSON.stringify({ type: 'snapshot', queue })))
  })
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'test-token' } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: { role: 'CUSTOMER', shop_ids: [] } })
    if (path.endsWith('/wait-estimate')) {
      return route.fulfill({ json: {
        source: 'simulated', estimated_minutes: 6.5, service_starts_at: '2026-12-10T09:30:00Z',
        congestion: 'MODERATE', validation_error_p90_minutes: null,
      } })
    }
    return route.fulfill({ json: queue })
  })
  await page.goto(`/portal/customer/bookings/${booking}/queue`)
  await expect(page.getByRole('heading', { name: 'Estimated wait' })).toBeVisible()
  await expect(page.getByText('6.5 minutes')).toBeVisible()
  await expect(page.getByText('Moderate', { exact: true })).toBeVisible()
  await expect(page.getByText('Model trained on simulated queue data.')).toBeVisible()
})

test('a government administrator can view model validation and data provenance', async ({ page }) => {
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'admin-token' } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: { role: 'GOVERNMENT_ADMIN', shop_ids: [] } })
    return route.fulfill({ json: {
      recorded_waits: 180, minimum_training_waits: 150, model: {
        source: 'recorded', trained_at: '2026-12-10T09:30:00Z', training_rows: 144, validation_rows: 36,
        mae: 2.3, fallback_mae: 3.4, rmse: 3.1, r_squared: 0.88, p90_error: 5.2, prediction_enabled: true,
      },
    } })
  })
  await page.goto('/portal/government')
  await page.getByRole('link', { name: 'Wait-time model' }).click()
  await expect(page.getByText('Model trained on recorded queue waits.')).toBeVisible()
  await expect(page.getByText('2.3 minutes')).toBeVisible()
  await expect(page.getByText('0.88')).toBeVisible()
})

test('live Phase 9 · a waiting customer gets a live fallback estimate', async ({ page }) => {
  test.skip(!live, 'Requires disposable PostgreSQL queue records')
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(live.customer.email)
  await page.getByLabel('Password', { exact: true }).fill(live.customer.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
  await page.goto(`/portal/customer/bookings/${live.booking_id}/queue`)
  await expect(page.getByText('Live updates connected')).toBeVisible()
  await expect(page.getByText('Your queue position')).toContainText('2')
  await expect(page.getByRole('heading', { name: 'Estimated wait' })).toBeVisible()
  await expect(page.getByText('Estimated from queue position and service pace.')).toBeVisible()
  await expect(page.getByText('Expected service start')).toBeVisible()
})
