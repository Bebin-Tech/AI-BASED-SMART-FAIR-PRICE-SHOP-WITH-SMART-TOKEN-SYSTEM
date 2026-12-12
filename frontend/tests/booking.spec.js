import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const fixture = JSON.parse(process.env.FPS_E2E_BOOKING_FIXTURE || 'null')

async function signIn(page, account) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

test('customer sees only available collection slots and books the selected slot', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-11T12:00:00Z'))
  const shopId = '1f2943d4-6b99-4a45-8c93-eee673bab7ea'
  let booked
  const available = {
    id: 'available-slot', capacity: 2, available: 1,
    starts_at: '2027-01-01T04:30:00Z', ends_at: '2027-01-01T05:30:00Z',
  }
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/v1/auth/refresh') return route.fulfill({ json: { access_token: 'test-token' } })
    if (path === '/api/v1/auth/me') return route.fulfill({ json: { role: 'CUSTOMER', shop_ids: [] } })
    if (path === `/api/v1/customer/shops/${shopId}`) {
      return route.fulfill({ json: { id: shopId, name: 'Test collection shop' } })
    }
    if (path.endsWith('/slots')) {
      return route.fulfill({ json: { items: [available, { ...available, id: 'full-slot', available: 0 }] } })
    }
    if (path.endsWith('/bookings') && route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toEqual({ slot_id: available.id })
      booked = { ...available, id: 'test-booking', shop_name: 'Test collection shop',
        token_number: 'TEST-20270101-001', status: 'BOOKED', can_manage: true, has_qr: true }
      return route.fulfill({ status: 201, json: booked })
    }
    if (path.endsWith('/bookings')) return route.fulfill({ json: { items: booked ? [booked] : [], has_more: false } })
    return route.fulfill({ status: 404 })
  })
  await page.setViewportSize({ width: 360, height: 780 })
  await page.goto(`/portal/customer/shops/${shopId}/book`)
  await expect(page.getByRole('radio').nth(1)).toBeDisabled()
  await page.getByRole('radio').first().check()
  await page.getByRole('button', { name: 'Book collection slot' }).click()
  await expect(page.getByRole('heading', { name: 'TEST-20270101-001' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Download QR token' })).toBeVisible()
  const downloading = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Add to calendar' }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe('smartration-collection.ics')
  const calendar = await readFile(await download.path(), 'utf8')
  expect(calendar).toContain('DTSTART:20270101T043000Z\r\nDTEND:20270101T053000Z')
  expect(calendar).toContain('LOCATION:Test collection shop')
  expect(calendar).not.toContain('TEST-20270101-001')
})

test('live Phase 5 · customer books, downloads, reschedules and cancels', async ({ page }) => {
  test.skip(!fixture, 'Requires an isolated PostgreSQL booking fixture')
  await signIn(page, fixture.customer)
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
  await page.goto(`/portal/customer/shops/${fixture.shop_id}`)
  await page.getByRole('link', { name: 'Book collection slot' }).click()
  await page.getByLabel('Collection date').fill(fixture.day)
  const recommended = page.getByRole('radio', { name: /recommended slot/i })
  await expect(recommended).toHaveAccessibleName(/4 minutes/i)
  await recommended.check()
  await expect(page.getByRole('radio').first()).toBeDisabled()
  await page.getByRole('button', { name: 'Book collection slot' }).click()
  await expect(page.getByRole('heading', { name: 'My bookings' })).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download QR token' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/\.png$/)
  expect(await download.failure()).toBeNull()

  await page.getByRole('link', { name: 'Reschedule' }).click()
  await page.getByLabel('Collection date').fill(fixture.day)
  await page.getByRole('radio').nth(3).check()
  await page.getByRole('button', { name: 'Reschedule', exact: true }).click()
  await expect(page.getByText('Cancelled', { exact: true })).toHaveCount(1)
  await page.getByRole('button', { name: 'Cancel booking', exact: true }).click()
  await page.getByRole('button', { name: 'Confirm cancellation', exact: true }).click()
  await expect(page.getByText('Cancelled', { exact: true })).toHaveCount(2)
  await expect(page.getByRole('button', { name: 'Download QR token' })).toHaveCount(0)
})

test('live Phase 5 · shop staff verify the backend-generated QR image', async ({ page }) => {
  test.skip(!fixture, 'Requires an isolated PostgreSQL booking fixture')
  await signIn(page, fixture.staff)
  await page.getByRole('navigation', { name: 'Portal navigation' }).getByRole('link', { name: 'Verify QR token' }).click()
  await expect(page.getByRole('heading', { name: 'Verify QR token', exact: true })).toBeVisible()
  await page.getByLabel('QR image (PNG or JPEG)').setInputFiles({
    name: 'token.png', mimeType: 'image/png', buffer: Buffer.from(fixture.qr, 'base64'),
  })
  await page.getByRole('button', { name: 'Verify QR token', exact: true }).click()
  await expect(page.getByRole('status')).toContainText(fixture.qr_number)
  await expect(page.getByRole('status')).toContainText('Waiting')
})

test('live Phase 5 · shop admin adds a collection slot and updates its daily limit', async ({ page }) => {
  test.skip(!fixture, 'Requires an isolated PostgreSQL booking fixture')
  await signIn(page, fixture.operator)
  await page.getByRole('navigation', { name: 'Portal navigation' }).getByRole('link', { name: 'Manage slots' }).click()
  await page.getByLabel('Collection date').fill(fixture.day)
  await page.getByLabel('Daily token limit').fill('119')
  await page.getByRole('button', { name: 'Save daily limit' }).click()
  await expect(page.getByText('Changes saved.')).toBeVisible()
  await expect(page.getByLabel('Daily token limit')).toHaveValue('119')
  await page.getByLabel('Start time (IST)').fill('15:00')
  await page.getByLabel('End time (IST)').fill('16:00')
  await page.getByLabel('Slot capacity').fill('7')
  await page.getByRole('button', { name: 'Add slot' }).click()
  await expect(page.getByText('7 / 7')).toBeVisible()
})
