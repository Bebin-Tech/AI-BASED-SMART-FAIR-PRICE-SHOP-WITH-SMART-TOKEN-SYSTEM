import { expect, test } from '@playwright/test'

const district = { id: '62128cc3-c9a5-488e-9867-606062827ac8', name: 'Chennai' }
const shop = {
  id: '5617e7b4-819e-45db-a8da-20388c4a91b7', code: 'CH-101', name: 'Adyar Fair Price Shop',
  locality: 'Adyar', address: '12 Canal Road', working_hours: '09:00–17:00',
  district_id: district.id, district_name: district.name,
}

async function mockCustomer(page) {
  let profile = null
  let card = null
  const token = 'customer-test-token'
  await page.route('**/api/v1/**', route => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: token } })
    expect(request.headers().authorization).toBe(`Bearer ${token}`)
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: '7cb96909-cf70-45e6-860c-38d739b7ffe7', role: 'CUSTOMER', email: 'customer@example.com', shop_ids: [],
    } })
    if (path.endsWith('/districts')) return route.fulfill({ json: { items: [district], has_more: false } })
    if (path.endsWith('/profile')) {
      if (request.method() === 'PUT') profile = request.postDataJSON()
      return route.fulfill({ json: profile })
    }
    if (path.endsWith('/ration-card')) {
      if (request.method() === 'PUT') {
        const { number, household_size: size } = request.postDataJSON()
        card = { masked_number: number ? `•••• ${number.slice(-4)}` : card.masked_number, household_size: size }
      }
      return route.fulfill({ json: card })
    }
    if (path.endsWith('/shops')) {
      const matches = !url.searchParams.has('q') || url.searchParams.get('q') === shop.code
      return route.fulfill({ json: { items: matches ? [shop] : [], has_more: false } })
    }
    if (path.endsWith('/collection-readiness')) return route.fulfill({ json: {
      month: '2026-12-01', has_ration_card: true,
      items: [
        { commodity_id: 'rice', name: 'Rice', unit: 'kg', remaining_quantity: '16.875', shop_quantity: '10.000' },
        { commodity_id: 'dal', name: 'Dal', unit: 'kg', remaining_quantity: '2.000', shop_quantity: null },
      ],
    } })
    if (path.endsWith(shop.id)) return route.fulfill({ json: shop })
    if (path.endsWith('/entitlements')) return route.fulfill({ json: {
      month: '2026-12-01', has_ration_card: true, items: [
        { commodity_id: shop.id, name: 'Rice', name_ta: 'அரிசி', unit: 'kg',
          allocated_quantity: '20.000', distributed_quantity: '3.125', remaining_quantity: '16.875' },
      ],
    } })
    return route.fulfill({ status: 404 })
  })
}

const live = JSON.parse(process.env.FPS_E2E_CUSTOMER_FIXTURE || 'null')

async function saveProfile(page, districtName) {
  await page.goto('/portal/customer/profile')
  await page.getByLabel('Full name').fill('Asha Kumar')
  await page.getByLabel('Locality').fill('Adyar')
  await page.getByLabel('District', { exact: true }).selectOption({ label: districtName })
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Changes saved.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Full name')).toHaveValue('Asha Kumar')
}

async function searchAndView(page, location) {
  await page.goto('/portal/customer/shops')
  await page.getByLabel('Name, location or shop ID').fill(location.code)
  await page.getByLabel('District', { exact: true }).selectOption({ label: location.district_name })
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('link', { name: `Shop details ${location.name}` }).click()
  await expect(page.getByRole('heading', { name: location.name, exact: true })).toBeVisible()
  await expect(page.getByText(location.address)).toBeVisible()
  await expect(page.getByText(location.working_hours)).toBeVisible()
  if (location === shop) {
    await expect(page.getByRole('heading', { name: 'Collection readiness' })).toBeVisible()
    await expect(page.getByText('Below your remaining entitlement')).toBeVisible()
    await expect(page.getByText('Stock record unavailable')).toBeVisible()
  }
  await page.getByRole('link', { name: 'Back to shops' }).click()
  await expect(page.getByLabel('Name, location or shop ID')).toHaveValue(location.code)
}

test('customer records, card masking, discovery, and Tamil entitlements on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  await mockCustomer(page)
  await saveProfile(page, district.name)
  await page.goto('/portal/customer/ration-card')
  await page.getByLabel('Ration card number').fill('TN-1234-2771')
  await page.getByLabel('Household size').fill('3')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('•••• 2771')).toBeVisible()
  await expect(page.getByLabel('Ration card number')).toHaveCount(0)

  await searchAndView(page, shop)
  await page.getByRole('button', { name: 'Service menu' }).click()
  await page.getByRole('navigation').getByRole('link', { name: 'Monthly entitlements' }).click()
  await expect(page.getByText('16.875 kg')).toBeVisible()
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await expect(page.getByRole('heading', { name: 'அரிசி' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('live Phase 4 · customer can edit real records and open a catalog shop', async ({ page }) => {
  test.skip(!live, 'Requires an isolated PostgreSQL fixture')
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill(live.email)
  await page.getByLabel('Password', { exact: true }).fill(live.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
  await saveProfile(page, live.shop.district_name)
  await page.goto('/portal/customer/ration-card')
  await expect(page.getByText(live.masked)).toBeVisible()
  await page.getByLabel('Household size').fill('4')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Changes saved.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Household size')).toHaveValue('4')
  await searchAndView(page, live.shop)
  await page.getByRole('navigation').getByRole('link', { name: 'Monthly entitlements' }).click()
  await expect(page.getByText('16.875 kg')).toBeVisible()
})
