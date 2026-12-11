import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_PUBLICATION_PREVIEW || 'null')

test('preview admin receives one alert and manually publishes only the reviewed totals', async ({ page, browser, baseURL }) => {
  test.skip(!fixture, 'Requires the isolated Vercel publication preview')
  const month = fixture.month.slice(0, 7)
  test.setTimeout(90000)
  const publicContext = await browser.newContext({ baseURL })
  try {
    const publicPage = await publicContext.newPage()
    const publicApi = '/api/v1/public/statistics'
    const dashboard = await publicPage.goto('/transparency')
    expect(dashboard.status()).toBe(200)
    await expect(publicPage.getByText('No statistics have been approved for publication.')).toBeVisible({ timeout: 15000 })
    expect(await (await publicContext.request.get(publicApi)).json()).toEqual([])

    await page.goto('/portal/government/notifications')
    await page.getByLabel('Email address').fill(fixture.email)
    await page.getByLabel('Password', { exact: true }).fill(fixture.password)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Monthly public statistics are ready for review' })).toHaveCount(1)
    await page.getByRole('link', { name: 'View record' }).click()
    await expect(page.getByLabel('Completed month')).toHaveValue(month)
    await expect(page.getByRole('heading', { name: 'Publication preview' })).toBeVisible()
    await expect(page.getByText('10', { exact: true })).toBeVisible()
    await expect(page.getByText('Withheld', { exact: true })).toBeVisible()
    expect(await (await publicContext.request.get(publicApi)).json()).toEqual([])

    const approved = page.waitForResponse(response => response.request().method() === 'POST' &&
      response.url().endsWith(`/government/transparency/${fixture.month}`))
    await page.getByRole('button', { name: 'Approve and publish these totals' }).click()
    expect((await approved).status()).toBe(201)
    await expect(page.getByRole('heading', { name: 'Published snapshot' })).toBeVisible()

    await publicPage.reload()
    await expect(publicPage.getByRole('heading', { name: month })).toBeVisible()
    await expect(publicPage.getByText('10', { exact: true })).toBeVisible()
    await expect(publicPage.getByText('Withheld', { exact: true })).toBeVisible()
    expect(await (await publicContext.request.get(publicApi)).json()).toEqual([
      { month: fixture.month, distributions: 10, participating_shops: null },
    ])
  } finally {
    await publicContext.close()
  }
})
