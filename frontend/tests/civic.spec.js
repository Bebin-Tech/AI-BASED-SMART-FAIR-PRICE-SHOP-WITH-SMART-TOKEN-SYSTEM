import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const wcag = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test('sign-in and the Civic Modern preview pass axe in light and dark modes', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.goto('/sign-in')
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
  expect((await new AxeBuilder({ page }).withTags(wcag).analyze()).violations).toEqual([])
  await page.goto('/design-system')
  await expect(page.getByRole('heading', { name: 'Civic Modern components' })).toBeVisible()
  await page.getByRole('button', { name: 'Use light theme' }).click()
  await page.getByRole('button', { name: 'Use dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect((await new AxeBuilder({ page }).withTags(wcag).analyze()).violations).toEqual([])
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})

test('customer navigation and account fit 360px in Tamil and pass axe', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 })
  await page.addInitScript(() => localStorage.setItem('fps-language', 'ta'))
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'a11y-test' } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 'test', role: 'CUSTOMER', email: 'accessibility@example.com', shop_ids: [],
    } })
    if (path.endsWith('/notifications/unread-count')) return route.fulfill({ json: { count: 0 } })
    return route.fulfill({ status: 404 })
  })
  await page.goto('/portal/customer/account')
  await expect(page.locator('html')).toHaveAttribute('lang', 'ta')
  await expect(page.getByRole('navigation', { name: 'வாடிக்கையாளர் குறுக்குவழிகள்' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  const result = await new AxeBuilder({ page }).withTags(wcag).analyze()
  expect(result.violations).toEqual([])
})
