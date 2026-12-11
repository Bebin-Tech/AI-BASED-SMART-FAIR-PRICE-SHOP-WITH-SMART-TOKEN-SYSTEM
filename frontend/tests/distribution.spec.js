import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const fixture = JSON.parse(process.env.FPS_E2E_DISTRIBUTION_FIXTURE || 'null')
const nav = page => page.getByRole('navigation', { name: 'Portal navigation' })

async function signIn(page, account, heading) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
}

test('live Phase 14 · four roles take one booking through distribution and government reporting', async ({ page, browser, baseURL }) => {
  test.skip(!fixture, 'Requires disposable PostgreSQL distribution data')
  test.setTimeout(270_000)
  const staffContext = await browser.newContext({ baseURL })
  const customerContext = await browser.newContext({ baseURL })
  const governmentContext = await browser.newContext({ baseURL })
  const ownerContext = fixture.household_card ? await browser.newContext({ baseURL }) : null
  try {
    const staff = await staffContext.newPage()
    const customer = await customerContext.newPage()
    const government = await governmentContext.newPage()
    await signIn(page, fixture.admin, 'Shop admin dashboard')
    await nav(page).getByRole('link', { name: 'Inventory' }).click()
    const setup = page.locator('form').filter({ has: page.getByRole('heading', { name: 'Configure commodity stock' }) })
    await setup.getByLabel('Commodity', { exact: true }).selectOption(fixture.rice)
    await setup.getByLabel('Low-stock threshold').fill('3')
    await setup.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(page.getByRole('rowheader', { name: fixture.rice_name })).toBeVisible()
    const movement = page.locator('form').filter({ has: page.getByRole('heading', { name: 'Update stock' }) })
    await movement.getByLabel('Commodity', { exact: true }).selectOption(fixture.rice)
    await movement.getByLabel('Quantity received').fill('10.5')
    await movement.getByLabel('Reason', { exact: true }).fill('Test delivery')
    await movement.getByRole('button', { name: 'Record stock update' }).click()
    await expect(page.getByText('Test delivery')).toBeVisible()

    await signIn(staff, fixture.staff, 'Shop staff dashboard')
    const owner = ownerContext ? await ownerContext.newPage() : customer
    await signIn(customer, ownerContext ? fixture.representative : fixture.customer, 'Customer')
    if (ownerContext) {
      await signIn(owner, fixture.customer, 'Customer')
      await nav(owner).getByRole('link', { name: 'Family members' }).click()
      await owner.getByLabel('Representative account ID').fill(fixture.representative_id)
      await owner.getByRole('button', { name: 'Authorize representative' }).click()
      await expect(owner.getByRole('button', { name: 'Revoke authorization' })).toBeVisible()
    }
    await nav(page).getByRole('link', { name: 'Manage slots' }).click()
    const minute = 60_000
    const startsAt = Math.ceil((Date.now() + 90_000) / minute) * minute
    const toIST = milliseconds => new Date(milliseconds + 330 * minute).toISOString()
    const start = toIST(startsAt)
    const end = toIST(startsAt + 5 * minute)
    const day = start.slice(0, 10)
    test.skip(day !== toIST(Date.now()).slice(0, 10) || day !== end.slice(0, 10),
      'Run outside the last eight minutes of the shop day so the slot and queue use the same date')
    await page.getByLabel('Collection date').fill(day)
    await page.getByLabel('Start time (IST)').fill(start.slice(11, 16))
    await page.getByLabel('End time (IST)').fill(end.slice(11, 16))
    await page.getByLabel('Slot capacity').fill('2')
    await page.getByRole('button', { name: 'Add slot' }).click()
    await expect(page.getByText('2 / 2')).toBeVisible()

    await customer.goto(`/portal/customer/shops/${fixture.shop_id}`)
    await customer.getByRole('link', { name: 'Book collection slot' }).click()
    if (ownerContext) await customer.getByLabel('Collection ration card').selectOption(fixture.household_card)
    await customer.getByLabel('Collection date').fill(day)
    await customer.getByRole('radio').check()
    await customer.getByRole('button', { name: 'Book collection slot' }).click()
    await expect(customer.getByRole('heading', { name: 'My bookings' })).toBeVisible()
    const ticket = customer.locator('.token-ticket').filter({ hasText: fixture.shop_code })
    const pendingQr = customer.waitForEvent('download')
    await ticket.getByRole('button', { name: 'Download QR token' }).click()
    const qr = await pendingQr
    await ticket.getByRole('link', { name: 'View queue' }).click()
    await expect(customer.getByText('Live updates connected')).toBeVisible()

    if (!ownerContext) {
      await nav(page).getByRole('link', { name: 'Shop customers' }).click()
      await page.getByRole('link', { name: 'Manage entitlements' }).click()
      await page.getByLabel('Commodity', { exact: true }).selectOption(fixture.rice)
      await page.getByLabel('Allocated', { exact: true }).fill('8')
      await page.getByRole('button', { name: 'Save', exact: true }).click()
      await expect(page.getByText('8 kg · Remaining 8 kg')).toBeVisible()
    }

    await nav(staff).getByRole('link', { name: 'Verify QR token' }).click()
    await staff.getByLabel('QR image (PNG or JPEG)').setInputFiles({
      name: qr.suggestedFilename(), mimeType: 'image/png', buffer: await readFile(await qr.path()),
    })
    await expect.poll(() => Date.now(), { timeout: 160_000, intervals: [1000] }).toBeGreaterThanOrEqual(startsAt)
    await staff.getByRole('button', { name: 'Verify QR token', exact: true }).click()
    await expect(staff.getByRole('status')).toContainText('Waiting')
    await expect(customer.getByText('Your queue position')).toContainText('1')
    await nav(staff).getByRole('link', { name: 'Live queue' }).click()
    await staff.getByRole('button', { name: 'Call next' }).click()
    const nowServing = customer.getByRole('heading', { name: 'Now serving', exact: true }).locator('..')
    await expect(nowServing).toContainText(fixture.shop_code)
    await staff.getByRole('link', { name: 'Record distribution' }).click()
    await staff.getByLabel(`Distributed ${fixture.rice_name}`).fill('3.25')
    await staff.getByRole('button', { name: 'Record distribution' }).click()
    await staff.getByRole('button', { name: 'Confirm ration distribution' }).click()
    await expect(staff.getByRole('heading', { name: 'Distribution receipt' })).toBeVisible()
    await expect(staff.locator('.receipt-print')).toContainText('3.25 kg', { timeout: 20_000 })
    await expect(nowServing).toContainText('No token at the counter')

    if (ownerContext) {
      await nav(customer).getByRole('link', { name: 'Family members' }).click()
      await customer.getByLabel('Collection ration card').selectOption(fixture.household_card)
      await expect(customer.getByText(/Remaining 4\.750 kg/)).toBeVisible()
      await owner.reload()
      await expect(owner.getByText(/Remaining 4\.750 kg/)).toBeVisible()
      await expect(owner.getByText(fixture.representative_id + ' · 3.250 kg')).toBeVisible()
    }
    await nav(owner).getByRole('link', { name: 'Digital ration wallet' }).click()
    await expect(owner.getByRole('heading', { name: 'Digital ration wallet' })).toBeVisible()
    await expect(owner.getByText('4.75 kg')).toBeVisible()
    await owner.getByRole('link', { name: 'View receipt' }).click()
    await expect(owner.getByText('3.25 kg')).toBeVisible()
    await owner.evaluate(() => { window.print = () => { window.testPrintInvoked = true } })
    await owner.getByRole('button', { name: 'Print receipt' }).click()
    expect(await owner.evaluate(() => window.testPrintInvoked)).toBe(true)
    await nav(owner).getByRole('link', { name: 'Monthly entitlements' }).click()
    await expect(owner.getByText('4.75 kg')).toBeVisible()

    await nav(page).getByRole('link', { name: 'Inventory' }).click()
    await expect(page.getByRole('region', { name: 'Inventory', exact: true }).getByText('7.25 kg')).toBeVisible()

    await signIn(government, fixture.government, 'Government admin')
    await government.getByRole('combobox', { name: 'District', exact: true }).selectOption({ label: fixture.district })
    await government.getByRole('combobox', { name: 'Commodity', exact: true }).selectOption({ label: fixture.rice_name })
    await government.getByRole('combobox', { name: 'Token status', exact: true }).selectOption('COMPLETED')
    await government.getByRole('button', { name: 'Apply filters' }).click()
    const report = government.getByRole('table', { name: 'Operations report' })
    const row = report.getByRole('row').filter({ hasText: fixture.shop_code })
    await expect(row).toBeVisible()
    const headers = await report.getByRole('columnheader').allTextContents()
    for (const metric of ['Completed tokens', 'Distribution receipts']) {
      const column = headers.indexOf(metric)
      expect(column).toBeGreaterThan(0)
      await expect(row.getByRole('cell').nth(column - 1)).toHaveText('1')
    }
  } finally {
    await staffContext.close()
    await customerContext.close()
    await governmentContext.close()
    await ownerContext?.close()
  }
})
