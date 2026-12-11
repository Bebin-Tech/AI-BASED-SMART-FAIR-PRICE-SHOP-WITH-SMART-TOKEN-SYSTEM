import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const wcag = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test('sign-in and the Civic Modern preview use the light theme and pass axe', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.addInitScript(() => localStorage.setItem('fps-theme', 'dark'))
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.goto('/sign-in')
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'light')
  await expect(page.getByRole('button', { name: /use .* theme/i })).toHaveCount(0)
  expect((await new AxeBuilder({ page }).withTags(wcag).analyze()).violations).toEqual([])
  await page.goto('/design-system')
  await expect(page.getByRole('heading', { name: 'Civic Modern components' })).toBeVisible()
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'light')
  await expect(page.getByRole('button', { name: /use .* theme/i })).toHaveCount(0)
  expect((await new AxeBuilder({ page }).withTags(wcag).analyze()).violations).toEqual([])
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

test('desktop sidebar stays pinned while the header scrolls and mobile navigation overlays content', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'sidebar-test' } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 'test', role: 'CUSTOMER', email: 'sidebar@example.com', shop_ids: [],
    } })
    return route.fulfill({ status: 404 })
  })
  await page.setViewportSize({ width: 900, height: 750 })
  await page.goto('/portal/customer/account')
  const mobile = page.getByRole('button', { name: 'Service menu' })
  const desktop = page.getByRole('button', { name: 'Collapse or expand navigation' })
  const nav = page.getByRole('navigation', { name: 'Portal navigation' })
  const header = page.getByRole('banner')
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'light')
  await expect(header.getByRole('button', { name: /use .* theme/i })).toHaveCount(0)
  await expect(mobile).toBeHidden()
  await desktop.click()
  await expect(desktop).toHaveAttribute('aria-pressed', 'true')
  await expect(nav.getByRole('link', { name: 'Your account' })).toBeVisible()

  const main = page.getByRole('main')
  const sidebar = page.locator('aside.sidebar')
  const pinned = await sidebar.boundingBox()
  await main.evaluate(element => { element.style.minHeight = '200vh' })
  await main.hover({ position: { x: 20, y: 20 } })
  await page.mouse.wheel(0, 3000)
  await expect.poll(() => header.evaluate(element => element.getBoundingClientRect().bottom)).toBeLessThanOrEqual(0)
  const afterScroll = await sidebar.boundingBox()
  expect(Math.abs(afterScroll.y - pinned.y)).toBeLessThan(1)
  expect(afterScroll).toMatchObject({ x: pinned.x, width: pinned.width, height: pinned.height })
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0)
  await nav.getByRole('link', { name: 'Portal overview' }).click()
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0)
  await main.evaluate(element => { element.style.minHeight = '' })

  await page.setViewportSize({ width: 360, height: 750 })
  await expect(desktop).toBeHidden()
  const closed = await main.boundingBox()
  await mobile.click()
  await expect(nav).toBeVisible()
  expect((await main.boundingBox()).y).toBe(closed.y)
  await page.keyboard.press('Escape')
  await expect(mobile).toBeFocused()
  await expect(nav).toBeHidden()
  await mobile.click()
  await nav.getByRole('link', { name: 'Your account' }).click()
  await expect(nav).toBeHidden()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})
