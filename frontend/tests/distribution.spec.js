import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_E2E_DISTRIBUTION_FIXTURE || 'null')
const nav = page => page.getByRole('navigation', { name: 'Portal navigation' })

async function signIn(page, account, heading) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
}

test('live Phase 8 · inventory and allocation changes reach the ration receipt', async ({ page, browser, baseURL }) => {
  test.skip(!fixture, 'Requires disposable PostgreSQL distribution data')
  const staffContext = await browser.newContext({ baseURL })
  const customerContext = await browser.newContext({ baseURL })
  try {
    const staff = await staffContext.newPage()
    const customer = await customerContext.newPage()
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

    await nav(page).getByRole('link', { name: 'Shop customers' }).click()
    await page.getByRole('link', { name: 'Manage entitlements' }).click()
    await page.getByLabel('Commodity', { exact: true }).selectOption(fixture.rice)
    await page.getByLabel('Allocated', { exact: true }).fill('8')
    await page.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(page.getByText('8 kg · Remaining 8 kg')).toBeVisible()

    await signIn(staff, fixture.staff, 'Shop staff dashboard')
    await staff.getByRole('link', { name: 'Record distribution' }).click()
    await staff.getByLabel(`Distributed ${fixture.rice_name}`).fill('3.25')
    await staff.getByRole('button', { name: 'Record distribution' }).click()
    await staff.getByRole('button', { name: 'Confirm ration distribution' }).click()
    await expect(staff.getByRole('heading', { name: 'Distribution receipt' })).toBeVisible()
    await expect(staff.getByText('3.25 kg')).toBeVisible()

    await signIn(customer, fixture.customer, 'Customer')
    await nav(customer).getByRole('link', { name: 'Ration distributions' }).click()
    await customer.getByRole('link', { name: 'View receipt' }).click()
    await expect(customer.getByText('3.25 kg')).toBeVisible()
    await customer.evaluate(() => { window.print = () => { window.testPrintInvoked = true } })
    await customer.getByRole('button', { name: 'Print receipt' }).click()
    expect(await customer.evaluate(() => window.testPrintInvoked)).toBe(true)
    await nav(customer).getByRole('link', { name: 'Monthly entitlements' }).click()
    await expect(customer.getByText('4.75 kg')).toBeVisible()

    await nav(page).getByRole('link', { name: 'Inventory' }).click()
    await expect(page.getByRole('region', { name: 'Inventory', exact: true }).getByText('7.25 kg')).toBeVisible()
  } finally {
    await staffContext.close()
    await customerContext.close()
  }
})
