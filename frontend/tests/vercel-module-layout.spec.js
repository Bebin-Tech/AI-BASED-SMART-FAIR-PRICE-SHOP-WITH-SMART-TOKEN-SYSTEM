import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_E2E_LAYOUT_FIXTURE || 'null')

function modules(data) {
  const complaint = `complaints/${data.complaint}`
  const receipt = `distributions/${data.receipt}`
  const shop = `shops/${data.shop_id}`
  const booking = `bookings/${data.booking}`
  const operator = ['', 'account', 'notifications', 'shops', 'customers', 'bookings', 'verify-token',
    'queue', 'queue-display', 'inventory', 'distributions', receipt, `${shop}/distribution/${data.entry}`]
  return {
    government: { account: data.government, pages: ['', 'account', 'notifications', 'status', 'commodities',
      'wait-model', 'complaints', complaint] },
    'shop-admin': { account: data.admin, pages: [...operator, 'booking-slots', 'forecast',
      `forecast/${data.shop_id}/${data.rice}`, `${shop}/customers/${data.customer_id}/allocations`,
      'complaints', complaint] },
    'shop-staff': { account: data.staff, pages: operator },
    customer: { account: data.customer, pages: ['', 'account', 'notifications', 'profile', 'ration-card',
      'entitlements', 'shops', shop, `${shop}/book`, 'bookings', `${booking}/reschedule`, `${booking}/queue`,
      'distributions', receipt, 'complaints', 'complaints/new', complaint] },
  }
}

async function measure(page) {
  return page.evaluate(() => {
    const viewport = document.documentElement.clientWidth
    const controls = [...document.querySelectorAll('main :is(button,input,select,textarea,a)')]
      .filter(element => !element.closest('.civic-data-table') && element.getClientRects().length > 0)
      .flatMap(element => {
        const bounds = element.getBoundingClientRect()
        if (bounds.width <= 2 || (bounds.left >= -1 && bounds.right <= viewport + 1)) return []
        return [element.getAttribute('aria-label') || element.textContent.trim() || element.id || element.tagName]
      })
    const overflow = document.documentElement.scrollWidth - viewport
    const wide = overflow > 1 ? [...document.querySelectorAll('main *')]
      .filter(element => !element.closest('.civic-data-table') && element.getBoundingClientRect().right > viewport + 1)
      .slice(0, 12).map(element => `${element.tagName}.${element.getAttribute('class') || ''}`) : []
    return { overflow, controls, wide }
  })
}

for (const width of [1366, 769, 360, 320]) {
  for (const role of ['government', 'shop-admin', 'shop-staff', 'customer']) {
    test(`live module layouts · ${role} at ${width}px`, async ({ page }) => {
      test.skip(!fixture, 'Requires disposable live layout fixtures')
      const { account, pages } = modules(fixture)[role]
      const portal = `/portal/${role}`
      await page.setViewportSize({ width, height: width < 769 ? 800 : 900 })
      await page.goto('/sign-in')
      await page.getByLabel('Email address').fill(account.email)
      await page.getByLabel('Password', { exact: true }).fill(account.password)
      await page.getByRole('button', { name: 'Sign in', exact: true }).click()
      await expect(page).toHaveURL(new RegExp(`${portal}$`))

      const pending = new Set()
      let lastRequest = Date.now()
      page.on('request', request => {
        if (new URL(request.url()).pathname.startsWith('/api/')) pending.add(request)
      })
      function settle(request) {
        if (pending.delete(request)) lastRequest = Date.now()
      }
      page.on('requestfinished', settle)
      page.on('requestfailed', settle)

      for (const module of pages) {
        await test.step(module || 'overview', async () => {
          const path = module ? `${portal}/${module}` : portal
          lastRequest = Date.now()
          // Route changes stay in the signed-in SPA so the audit does not refresh the session for every page.
          if (module) await page.evaluate(destination => {
            const state = { idx: (history.state?.idx ?? 0) + 1 }
            history.pushState(state, '', destination)
            dispatchEvent(new PopStateEvent('popstate', { state }))
          }, path)
          await expect(page).toHaveURL(new RegExp(`${path}$`))
          const main = page.getByRole('main')
          await expect.soft(main.getByRole('heading', { level: 1 }).first(), path).toBeVisible()
          await expect.poll(() => pending.size === 0 && Date.now() - lastRequest >= 350, { timeout: 15_000 }).toBe(true)
          await expect.soft(main.getByRole('alert').filter({ hasText: /could not|unavailable|not found|try again/i }), path).toHaveCount(0)
          if (role === 'government' && !module) {
            await main.getByRole('combobox', { name: 'District', exact: true }).selectOption({ label: fixture.district })
            await main.getByRole('button', { name: 'Apply filters' }).click()
            const shopDetails = main.getByRole('rowheader').filter({ hasText: fixture.shop_code }).locator('small')
            await expect.soft(shopDetails, 'Shop code and district should have their own line').toHaveCSS('display', 'block')
          }
          const { overflow, controls, wide } = await measure(page)
          expect.soft(overflow, `${path} horizontal overflow. Elements: ${wide.join(', ')}`).toBeLessThanOrEqual(1)
          expect.soft(controls, `${path} controls outside the viewport`).toEqual([])
        })
      }
    })
  }
}
