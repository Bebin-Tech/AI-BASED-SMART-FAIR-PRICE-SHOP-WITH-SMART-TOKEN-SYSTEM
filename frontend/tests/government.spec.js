import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

const live = JSON.parse(process.env.FPS_E2E_GOVERNMENT_FIXTURE || 'null')
const reportPath = '/portal/government'

test('government report controls, accessible chart data and Tamil fit a phone viewport', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  const metrics = {
    shops: 1, active_shops: 1, bookings: 2, completed: 1, pending: 1,
    cancelled: 0, distributions: 1, low_stock: 1, open_complaints: 0,
  }
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    const group = url.searchParams.get('group')
    const payload = {
      '/api/v1/auth/refresh': { access_token: 'government-test' },
      '/api/v1/auth/me': { id: 'gov-test', role: 'GOVERNMENT_ADMIN', shop_ids: [] },
      '/api/v1/government/report-options': {
        today: '2026-12-10', districts: [{ id: 'abc', name: 'Test district' }],
        shops: [{ id: 'shop', name: 'Test shop', code: 'S001', district_id: 'abc' }], commodities: [],
      },
      '/api/v1/government/overview': {
        customers: 2, todays_bookings: 2, waiting: 1, observed_wait_minutes: 10, observed_wait_samples: 1,
        snapshot: metrics, stock: [{ unit: 'kg', quantity: '5.250' }],
        trend: [{ month: '2026-12-01', customers: 2, bookings: 2, distributions: 1 }], total_rows: 1,
        items: [{ ...metrics, name: group === 'district' ? 'Test district' : 'Test shop',
          code: group === 'district' ? null : 'S001', district: 'Test district' }],
      },
    }
    return Object.hasOwn(payload, url.pathname) ? route.fulfill({ json: payload[url.pathname] }) : route.fulfill({ status: 404 })
  })
  await page.goto(reportPath)
  await page.getByRole('combobox', { name: 'District', exact: true }).selectOption('abc')
  await page.getByRole('combobox', { name: 'Ration shop', exact: true }).selectOption('shop')
  await page.getByRole('combobox', { name: 'Group report by', exact: true }).selectOption('district')
  const request = page.waitForRequest(url => url.url().includes('/government/overview?') && url.url().includes('group=district'))
  await page.getByRole('button', { name: 'Apply filters' }).click()
  expect(new URL((await request).url()).searchParams.get('shop_id')).toBe('shop')
  await expect(page.getByRole('rowheader', { name: 'Test district', exact: true })).toBeVisible()
  await page.getByText('View chart data', { exact: true }).click()
  await expect(page.getByRole('table', { name: 'Monthly service activity' })).toBeVisible()
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await expect(page.getByRole('heading', { name: 'மாவட்ட வாரியான அறிக்கை' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('live government report filters PostgreSQL rows and downloads CSV and PDF', async ({ page }) => {
  test.skip(!live, 'Requires isolated PostgreSQL reporting records')
  await page.goto(reportPath)
  await page.getByLabel('Email address').fill(live.email)
  await page.getByLabel('Password', { exact: true }).fill(live.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByRole('combobox', { name: 'District', exact: true }).selectOption({ label: live.district })
  await page.getByRole('combobox', { name: 'Commodity', exact: true }).selectOption({ label: live.commodity })
  await page.getByRole('combobox', { name: 'Token status', exact: true }).selectOption('COMPLETED')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  const shopRow = page.getByRole('rowheader', { name: new RegExp(live.shop) })
  await expect(shopRow).toBeVisible()
  await expect(shopRow.locator('small')).toHaveCSS('display', 'block')
  await page.getByRole('combobox', { name: 'Group report by', exact: true }).selectOption('district')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('rowheader', { name: live.district, exact: true })).toBeVisible()
  for (const format of ['csv', 'pdf']) {
    const pending = page.waitForEvent('download')
    await page.getByRole('button', { name: `Download ${format.toUpperCase()}` }).click()
    const file = await pending
    expect(file.suggestedFilename()).toBe(`pds-district-report.${format}`)
    const bytes = await readFile(await file.path())
    if (format === 'csv') expect(bytes.toString()).toContain(`${live.district},,${live.district},1,1,1,1,0,0,1,0,1`)
    else expect(bytes.subarray(0, 5).toString()).toBe('%PDF-')
  }
})

test('live government risk review escalates an explained alert and records an audit event', async ({ page }) => {
  test.skip(!live?.alert_id, 'Requires isolated PostgreSQL risk review records')
  await page.goto('/portal/government/audit')
  await page.getByLabel('Email address').fill(live.email)
  await page.getByLabel('Password', { exact: true }).fill(live.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByLabel('Ration shop').selectOption(live.shop_id)
  const flag = page.getByRole('listitem').filter({ hasText: live.alert_id }).filter({ has: page.getByRole('button', { name: 'Escalate flag' }) })
  await expect(flag).toContainText('same ration card this month')
  await expect(flag).toContainText('Historical median')
  await flag.getByRole('button', { name: 'Escalate flag' }).click()
  await expect(page.getByText('Escalated', { exact: true })).toBeVisible()
  await expect(page.getByText('fraud.escalated', { exact: true })).toBeVisible()
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download audit CSV' }).click()
  const download = await pending
  const report = await readFile(await download.path(), 'utf8')
  expect(report).toContain('Event ID,Timestamp UTC,Action,Actor ID,Target ID')
  expect(report).toContain('fraud.escalated')
  await page.getByRole('link', { name: 'Approve public statistics' }).click()
  await expect(page.getByRole('heading', { name: 'Approve public statistics' })).toBeVisible()
  const anonymous = await page.request.get('/api/v1/public/statistics', { headers: { Cookie: '' } })
  expect(anonymous.ok()).toBe(true)
  expect(anonymous.headers()['cache-control']).toBe('no-store')
  for (const row of await anonymous.json()) {
    expect(Object.keys(row).sort()).toEqual(['distributions', 'month', 'participating_shops'])
  }
  await page.goto('/transparency')
  await expect(page.getByRole('heading', { name: 'Public distribution statistics' })).toBeVisible()
})

test('transparency requires reviewing month totals before publishing and supports withdrawal', async ({ page }) => {
  let published = null
  let withdrawn = false
  const candidate = { distributions: 25, participating_shops: null }
  await page.route('**/api/v1/**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'transparency-fixture' } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: { role: 'GOVERNMENT_ADMIN', shop_ids: [] } })
    if (path.endsWith('/public/statistics')) return route.fulfill({ json: published ? [published] : [] })
    if (path.endsWith('/transparency/2026-01-01')) {
      if (request.method() === 'POST') {
        expect(request.postDataJSON()).toEqual(candidate)
        published = { ...candidate, month: '2026-01-01' }
        return route.fulfill({ status: 201, json: published })
      }
      if (request.method() === 'DELETE') {
        withdrawn = true
        published = null
        return route.fulfill({ status: 204 })
      }
      return route.fulfill({ json: { candidate: published || withdrawn ? null : candidate, published, withdrawn } })
    }
    return route.fulfill({ status: 404 })
  })
  await page.goto('/portal/government/transparency')
  await expect(page.getByRole('button', { name: 'Approve and publish these totals' })).toHaveCount(0)
  await page.getByLabel('Completed month').fill('2026-01')
  await expect(page.getByText('Withheld', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Approve and publish these totals' }).click()
  await expect(page.getByRole('heading', { name: 'Published snapshot' })).toBeVisible()
  await page.getByRole('link', { name: 'View the public dashboard' }).click()
  await expect(page.getByRole('heading', { name: '2026-01' })).toBeVisible()
  await page.goBack()
  await page.getByLabel('Completed month').fill('2026-01')
  await page.getByRole('button', { name: 'Withdraw publication' }).click()
  await expect(page.getByText('This month’s publication was withdrawn.')).toBeVisible()
  await page.getByRole('link', { name: 'View the public dashboard' }).click()
  await expect(page.getByText('No statistics have been approved for publication.')).toBeVisible()
})
