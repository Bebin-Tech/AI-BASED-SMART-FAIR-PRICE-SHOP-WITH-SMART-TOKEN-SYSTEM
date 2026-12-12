import { expect, test } from '@playwright/test'

const roles = [
  { role: 'GOVERNMENT_ADMIN', path: 'government', name: 'Government admin', menu: 'Service status' },
  { role: 'SHOP_ADMIN', path: 'shop-admin', name: 'Shop admin dashboard', menu: 'Assigned shops' },
  { role: 'SHOP_STAFF', path: 'shop-staff', name: 'Shop staff dashboard', menu: 'Assigned shops' },
  { role: 'CUSTOMER', path: 'customer', name: 'Customer' },
]
const shopId = 'd9a12e46-a6b6-42f3-a499-72bf765b6029'
const fakeAccess = { access_token: 'test-token', token_type: 'bearer', expires_in: 900 }

async function mockAuth(page, role) {
  let active = false
  let loginRequests = 0
  const account = {
    id: '7cb96909-cf70-45e6-860c-38d739b7ffe7',
    email: 'portal-test@example.com',
    phone: null,
    role,
    shop_ids: role.startsWith('SHOP_') ? [shopId] : [],
  }
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/login')) {
      loginRequests += 1
      const { password } = route.request().postDataJSON()
      active = password === 'accepted-password'
      return route.fulfill(active ? { json: fakeAccess } : { status: 401, json: {} })
    }
    if (path.endsWith('/auth/register')) {
      active = true
      return route.fulfill({ status: 201, json: fakeAccess })
    }
    if (path.endsWith('/auth/firebase')) {
      expect(route.request().postDataJSON()).toEqual({ id_token: 'test-firebase-id-token' })
      active = true
      return route.fulfill({ json: fakeAccess })
    }
    if (path.endsWith('/auth/refresh')) {
      return route.fulfill(active ? { json: fakeAccess } : { status: 401, json: {} })
    }
    if (path.endsWith('/auth/me')) {
      expect(route.request().headers().authorization).toBe('Bearer test-token')
      return route.fulfill({ json: account })
    }
    if (path.endsWith('/auth/logout')) {
      expect(route.request().headers().authorization).toBe('Bearer test-token')
      active = false
      return route.fulfill({ status: 204 })
    }
    if (path.endsWith(`/shops/${shopId}/access`)) {
      expect(route.request().headers().authorization).toBe('Bearer test-token')
      return route.fulfill({ status: 204 })
    }
    if (path.endsWith('/health/ready')) {
      return route.fulfill({ json: { status: 'ok', database: 'connected' } })
    }
    return route.fulfill({ status: 404 })
  })
  return () => loginRequests
}

async function signIn(page, email, password) {
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

for (const entry of roles) {
  test(`${entry.name} lands in the correct portal and cannot open another role's route`, async ({ page }) => {
    await mockAuth(page, entry.role)
    const home = `/portal/${entry.path}`
    await page.goto(home)
    await expect(page).toHaveURL(/\/sign-in$/)
    await signIn(page, 'portal-test@example.com', 'accepted-password')
    await expect(page.getByRole('heading', { name: entry.name, exact: true })).toBeVisible()
    const nav = page.getByRole('navigation', { name: 'Portal navigation' })
    await expect(nav.getByRole('link', { name: 'Portal overview' })).toHaveAttribute('aria-current', 'page')
    await nav.getByRole('link', { name: 'Your account' }).click()
    await expect(page.getByText('portal-test@example.com')).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Your account' })).toBeVisible()
    if (entry.menu) await nav.getByRole('link', { name: entry.menu }).click()
    if (entry.role.startsWith('SHOP_')) {
      await expect(page.getByText(shopId)).toBeVisible()
      await page.getByRole('button', { name: 'Check access' }).click()
      await expect(page.getByText('Access confirmed.')).toBeVisible()
    }
    if (entry.role === 'GOVERNMENT_ADMIN') {
      await expect(page.getByText('The API is connected to the database.')).toBeVisible()
    }
    if (entry.role === 'CUSTOMER') {
      await expect(nav.getByRole('link', { name: 'Assigned shops' })).toHaveCount(0)
    }
    const other = roles.find(role => role.role !== entry.role)
    await page.goto(`/portal/${other.path}/account`)
    await expect(page.getByRole('heading', { name: 'Access restricted' })).toBeVisible()
    await expect(page.getByText('portal-test@example.com')).toHaveCount(0)
    await page.getByRole('link', { name: 'Return to your portal' }).click()
    const logout = page.getByRole('button', { name: 'Logout', exact: true })
    await logout.click()
    const dialog = page.getByRole('dialog', { name: 'Log out of SmartRation?' })
    await expect(dialog.getByRole('button', { name: 'Cancel', exact: true })).toBeFocused()
    await dialog.getByRole('button', { name: 'Cancel', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page).toHaveURL(new RegExp(home))
    await logout.click()
    await dialog.getByRole('button', { name: 'Logout', exact: true }).click()
    await expect(page).toHaveURL(/\/sign-in$/)
    await page.goto(`${home}/account`)
    await expect(page).toHaveURL(/\/sign-in$/)
  })
}

test('mobile logout dialog stays on screen and Escape keeps the customer signed in', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  await mockAuth(page, 'CUSTOMER')
  await page.goto('/portal/customer')
  await signIn(page, 'portal-test@example.com', 'accepted-password')
  const logout = page.getByRole('button', { name: 'Logout', exact: true })
  await expect(logout).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await logout.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  expect((await dialog.boundingBox()).width).toBeLessThan(360)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(logout).toBeFocused()
  await expect(page).toHaveURL(/\/portal\/customer$/)
})

test('login rejects invalid credentials and opens a valid deep link after sign-in', async ({ page }) => {
  const loginCount = await mockAuth(page, 'CUSTOMER')
  await page.goto('/portal/customer/account')
  await expect(page).toHaveURL(/\/sign-in$/)
  await signIn(page, 'incorrect', 'accepted-password')
  expect(loginCount()).toBe(0)
  await signIn(page, 'portal-test@example.com', 'incorrect-password')
  await expect(page.getByRole('alert')).toHaveText('Check your email address and password.')
  await signIn(page, 'portal-test@example.com', 'accepted-password')
  await expect(page).toHaveURL(/\/portal\/customer\/account$/)
})

test('Tamil persists across registration and reload on a mobile viewport', async ({ page }) => {
  await mockAuth(page, 'CUSTOMER')
  await page.setViewportSize({ width: 360, height: 780 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'ta')
  await expect(page.getByRole('heading', { name: 'உள்நுழையுங்கள்', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'உள்நுழையுங்கள்', exact: true })).toBeInViewport()
  await page.getByRole('link', { name: 'கணக்கை உருவாக்குங்கள்' }).click()
  await expect(page.getByRole('heading', { name: 'வாடிக்கையாளர் கணக்கை உருவாக்குங்கள்' })).toBeVisible()
  await page.getByLabel('மின்னஞ்சல் முகவரி').fill('portal-test@example.com')
  await page.getByLabel('கடவுச்சொல்', { exact: true }).fill('accepted-password')
  await page.getByRole('button', { name: 'கணக்கை உருவாக்குங்கள்' }).click()
  await expect(page.getByRole('heading', { name: 'வாடிக்கையாளர்' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'வாடிக்கையாளர்' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  await page.getByRole('button', { name: 'English' }).click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
})

test('session failure is visible and retry restores sign-in', async ({ page }) => {
  let offline = true
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({
    status: offline ? 503 : 401, json: {},
  }))
  await page.goto('/')
  await expect(page.getByRole('alert')).toHaveText('We could not connect to the sign-in service.')
  offline = false
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
})

test('phone sign-in requests and confirms a code before calling the backend', async ({ page }) => {
  await mockAuth(page, 'CUSTOMER')
  await page.route('**/src/services/phone.js', route => route.fulfill({
    contentType: 'application/javascript',
    body: `
      export const phoneEnabled = true
      export async function sendCode(_, phone) {
        if (phone !== '+919876543210') throw new Error('Unexpected number')
        return async (code) => {
          if (code !== '123456') throw { code: 'auth/invalid-verification-code' }
          return 'test-firebase-id-token'
        }
      }
    `,
  }))
  await page.goto('/sign-in')
  await page.getByRole('link', { name: 'Sign in with mobile OTP' }).click()
  await page.getByLabel('Mobile number').fill('+919876543210')
  await page.getByRole('button', { name: 'Send code' }).click()
  await page.getByLabel('Verification code').fill('987654')
  await page.getByRole('button', { name: 'Verify and sign in' }).click()
  await expect(page.getByRole('alert')).toHaveText('The code is incorrect or has expired.')
  await page.getByLabel('Verification code').fill('123456')
  await page.getByRole('button', { name: 'Verify and sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible()
})

const live = JSON.parse(process.env.FPS_E2E_LIVE_CREDENTIALS || '{}')

for (const entry of roles) {
  test(`live API · ${entry.name} can sign in and restore a browser session`, async ({ page }) => {
    const credentials = live[entry.role]
    test.skip(!credentials, 'Requires credentials for an isolated test account')
    await page.goto('/sign-in')
    await signIn(page, credentials.email, credentials.password)
    await expect(page.getByRole('heading', { name: entry.name, exact: true })).toBeVisible({ timeout: 20_000 })
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: entry.name, exact: true })).toBeVisible()
    const menu = page.getByRole('navigation', { name: 'Portal navigation' })
    if (entry.role.startsWith('SHOP_')) {
      await menu.getByRole('link', { name: 'Assigned shops' }).click()
      await page.getByRole('button', { name: 'Check access' }).click()
      await expect(page.getByText('Access confirmed.')).toBeVisible()
    }
    if (entry.role === 'GOVERNMENT_ADMIN') {
      await menu.getByRole('link', { name: 'Service status' }).click()
      await expect(page.getByText('The API is connected to the database.')).toBeVisible()
    }
    await page.getByRole('button', { name: 'Logout', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Logout', exact: true }).click()
    await expect(page).toHaveURL(/\/sign-in$/)
  })
}

test('sign-in explains a rate-limited request without clearing the email', async ({ page }) => {
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.route('**/api/v1/auth/login', route => route.fulfill({ status: 429, headers: { 'Retry-After': '120' } }))
  await page.goto('/sign-in')
  await page.getByLabel('Email address').fill('limited@example.com')
  await page.getByLabel('Password', { exact: true }).fill('test-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Too many sign-in attempts')
  await expect(page.getByLabel('Email address')).toHaveValue('limited@example.com')
})
