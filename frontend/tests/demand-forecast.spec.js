import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_E2E_FORECAST_FIXTURE || 'null')
const shopId = '414793a3-58dd-4a48-85c8-b6483cab3c96'
const commodityId = '8af1e067-f3d7-419d-9f71-6efb44905a31'

async function signIn(page, account, title) {
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
}

test('forecast keeps missing-history rows visible while allowing scoped search on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'admin-test-token' } })
    if (url.pathname.endsWith('/auth/me')) return route.fulfill({ json: { role: 'SHOP_ADMIN', shop_ids: [shopId] } })
    if (url.pathname.endsWith('/operator/shops')) return route.fulfill({ json: [{ id: shopId, name: 'Forecast shop', code: 'FC' }] })
    const commodity = { id: commodityId, code: 'RICE', name: 'Forecast rice', unit: 'kg' }
    return route.fulfill({ json: {
      shop_name: 'Forecast shop', month: '2026-12-01', has_more: false,
      items: url.searchParams.get('q') ? [] : [{
        commodity, on_hand: '2.000', low_stock_level: '3.000', low_stock: true,
        distributed_this_month: '0.000', contiguous_history_months: 0, forecast: null,
      }],
    } })
  })
  await page.goto('/portal/shop-admin/forecast')
  await expect(page.getByText('Insufficient recorded history')).toBeVisible()
  await expect(page.getByText('Low stock', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByLabel('Search commodities').fill('unavailable')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByText('No configured commodities match this search.')).toBeVisible()
})

test('live Phase 10 · shop admin reviews shortage, chart and CSV using recorded distributions', async ({ page }) => {
  test.skip(!fixture, 'Requires a disposable PostgreSQL forecast fixture')
  await signIn(page, fixture.admin, 'Shop admin dashboard')
  await page.getByRole('navigation', { name: 'Portal navigation' }).getByRole('link', { name: 'Stock demand forecast' }).click()
  await expect(page.getByText(fixture.shop_name, { exact: true })).toBeVisible()
  const row = page.getByRole('row').filter({ hasText: 'Forecast rice' })
  await expect(row).toContainText('Shortage projected')
  await expect(row).toContainText('13 kg')
  await expect(page.getByText('Insufficient recorded history')).toBeVisible()
  await page.getByLabel('Search commodities').fill('rice')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Forecast dal' })).toHaveCount(0)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download forecast CSV' }).click()
  expect((await download).suggestedFilename()).toMatch(/^stock-forecast-.*\.csv$/)
  await row.getByRole('link', { name: 'Forecast rice' }).click()
  await expect(page.getByText('Estimated demand next month', { exact: true })).toBeVisible()
  await expect(page.getByText('Next month’s shortage without new deliveries', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Monthly stock utilization' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Monthly stock utilization' }).getByText('22 kg')).toBeVisible()
  await expect(page.locator('.stock-history-chart svg').first()).toBeVisible()
})

test('live Phase 10 · shop staff have no demand forecast route', async ({ page }) => {
  test.skip(!fixture, 'Requires a disposable PostgreSQL forecast fixture')
  await signIn(page, fixture.staff, 'Shop staff dashboard')
  await expect(page.getByRole('navigation', { name: 'Portal navigation' }).getByRole('link', { name: 'Stock demand forecast' })).toHaveCount(0)
  await page.goto('/portal/shop-admin/forecast')
  await expect(page.getByRole('heading', { name: 'Access restricted', exact: true })).toBeVisible()
})

test('government map selection filters shop comparisons on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 })
  const district = { id: 'chennai', name: 'Chennai' }
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'map-fixture' } })
    if (url.pathname.endsWith('/auth/me')) return route.fulfill({ json: { role: 'GOVERNMENT_ADMIN', shop_ids: [] } })
    if (url.pathname.endsWith('/government/report-options')) return route.fulfill({ json: { districts: [district], shops: [] } })
    if (url.pathname.endsWith('/government/overview')) return route.fulfill({ json: {
      start: '2026-11-12', end: '2026-12-11', total_rows: 1,
      items: [{ name: url.searchParams.has('district_id') ? 'Chennai test shop' : district.name, distributions: 7 }],
    } })
    return route.fulfill({ status: 404 })
  })
  await page.goto('/portal/government/intelligence')
  const region = page.getByRole('button', { name: 'Chennai, 7 distributions' })
  await region.focus()
  await page.keyboard.press('Enter')
  await expect(region).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('rowheader', { name: 'Chennai test shop' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('live Phase 10 · government intelligence compares distribution and downloads shortage data', async ({ page }) => {
  test.skip(!fixture?.government, 'Requires a disposable PostgreSQL government forecast fixture')
  await signIn(page, fixture.government, 'Government admin')
  await page.getByRole('link', { name: 'Government intelligence' }).click()
  await expect(page.locator('svg[aria-label="Tamil Nadu district map"] path')).toHaveCount(38)
  await expect(page.getByRole('heading', { name: 'District comparison' })).toBeVisible()
  await page.getByLabel('Comparison district').selectOption({ label: fixture.district_name })
  await expect(page.getByRole('rowheader', { name: new RegExp(fixture.shop_name) })).toBeVisible()
  const forecastShop = page.getByLabel('Forecast shop')
  const option = forecastShop.locator('option').filter({ hasText: fixture.shop_name })
  await expect(option).toHaveCount(1)
  await forecastShop.selectOption(await option.getAttribute('value'))
  const rice = page.getByRole('row').filter({ hasText: 'Forecast rice' })
  await expect(rice).toContainText('13 kg')
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download shortage CSV' }).click()
  const download = await pending
  expect(download.suggestedFilename()).toMatch(/stock-forecast/)
  expect(await download.failure()).toBeNull()
})
