import { expect, test } from '@playwright/test'

test.use({ viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true })

test('mobile accessibility settings persist in Tamil and offer installation', async ({ page }) => {
  await page.goto('/preferences')
  await expect(page.getByRole('heading', { name: 'Accessibility settings' })).toBeVisible()
  await page.getByLabel('Large text').check()
  await page.getByLabel('Low-bandwidth mode').check()
  await expect(page.locator('html')).toHaveCSS('font-size', '20px')
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await expect(page.getByRole('heading', { name: 'அணுகல் அமைப்புகள்' })).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('பெரிய எழுத்து')).toBeChecked()
  await expect(page.getByLabel('குறைந்த தரவுப் பயன்பாடு')).toBeChecked()
  await expect(page.locator('html')).toHaveAttribute('lang', 'ta')
  const widths = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
  expect(widths[0]).toBeLessThanOrEqual(widths[1])

  await page.evaluate(() => {
    const event = new Event('beforeinstallprompt', { cancelable: true })
    event.prompt = async () => { window.promptUsed = true }
    event.userChoice = Promise.resolve({ outcome: 'accepted' })
    window.dispatchEvent(event)
  })
  await page.getByRole('button', { name: 'ஸ்மார்ட்ரேஷனை நிறுவவும்' }).click()
  await expect(page.getByText('ஸ்மார்ட்ரேஷன் நிறுவப்பட்டுள்ளது.')).toBeVisible()
  expect(await page.evaluate(() => window.promptUsed)).toBe(true)
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.goto('/sign-in')
  const signInWidths = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
  expect(signInWidths[0]).toBeLessThanOrEqual(signInWidths[1])
})

test('mobile low-bandwidth mode keeps government comparisons while omitting the map', async ({ page }) => {
  const mapRequests = []
  await page.addInitScript(() => localStorage.setItem('fps-accessibility', JSON.stringify({ lowData: true })))
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/auth/refresh')) return route.fulfill({ json: { access_token: 'low-data-test' } })
    if (url.pathname.endsWith('/auth/me')) return route.fulfill({ json: { role: 'GOVERNMENT_ADMIN', shop_ids: [] } })
    if (url.pathname.endsWith('/report-options')) return route.fulfill({ json: { districts: [], shops: [] } })
    if (url.pathname.endsWith('/overview')) {
      if (url.searchParams.get('limit') === '100') mapRequests.push(url.href)
      return route.fulfill({ json: { items: [], start: '2026-12-01', end: '2026-12-11', total_rows: 0 } })
    }
    return route.fulfill({ status: 404 })
  })
  await page.goto('/portal/government/intelligence')
  await expect(page.getByLabel('Comparison district')).toBeVisible()
  await expect(page.getByText('No matching records.')).toBeVisible()
  await expect(page.locator('svg[aria-label="Tamil Nadu district map"]')).toHaveCount(0)
  expect(mapRequests).toEqual([])
})

test('live PWA serves install assets and keeps personal requests out of the offline cache', async ({ page, context, baseURL, request }) => {
  test.skip(!baseURL?.endsWith('.vercel.app') && process.env.FPS_PWA_PREVIEW !== '1', 'Requires the production build')
  await page.goto('/preferences')
  const manifest = await (await request.get('/manifest.webmanifest')).json()
  expect(manifest.display).toBe('standalone')
  expect(manifest.start_url).toBe('/')
  for (const icon of manifest.icons) {
    const response = await request.get(icon.src)
    expect(response.ok()).toBe(true)
    const png = await response.body()
    const size = Number(icon.sizes.split('x')[0])
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([size, size])
  }
  await page.evaluate(() => navigator.serviceWorker.ready)
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true)
  const cdp = await context.newCDPSession(page)
  const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors')
  expect(installabilityErrors.filter(error => error.errorId !== 'in-incognito')).toEqual([])
  await page.evaluate(() => fetch('/api/v1/auth/me'))
  await page.reload()
  const cachedPaths = await page.evaluate(async () => {
    const cache = await caches.open('smartration-static-v1')
    return (await cache.keys()).map(request => new URL(request.url).pathname)
  })
  expect(cachedPaths).toContain('/offline.html')
  expect(cachedPaths.some(path => path.startsWith('/assets/'))).toBe(true)
  expect(cachedPaths.every(path => path === '/offline.html' || path.startsWith('/assets/'))).toBe(true)
  await context.setOffline(true)
  try {
    await page.goto('/portal/customer/wallet')
    await expect(page.getByRole('heading', { name: 'SmartRation is offline' })).toBeVisible()
    await expect(page.locator('section[lang="ta"]')).toBeVisible()
  } finally {
    await context.setOffline(false)
  }
})
