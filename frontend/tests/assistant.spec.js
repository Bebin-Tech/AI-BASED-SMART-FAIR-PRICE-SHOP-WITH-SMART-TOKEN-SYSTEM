import { expect, test } from '@playwright/test'

const fixture = JSON.parse(process.env.FPS_E2E_DISTRIBUTION_FIXTURE || 'null')

test('assistant voice fills an editable transcript and reads answers in Tamil and English', async ({ page }) => {
  await page.addInitScript(() => {
    window.SpeechRecognition = class {
      start() {
        window.recognitionLocale = this.lang
        setTimeout(() => {
          this.onresult?.({ results: [[{ transcript: this.lang === 'ta-IN' ? 'எனது டோக்கன்' : 'my token' }]] })
          this.onend?.()
        }, 0)
      }
      stop() { this.onend?.() }
      abort() {}
    }
    Object.defineProperty(window, 'speechSynthesis', { value: {
      getVoices: () => ['en-IN', 'ta-IN'].map(lang => ({ localService: true, lang })),
      cancel() {},
      speak(utterance) { window.spokenLocale = utterance.lang },
    } })
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
  })
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.route('**/api/v1/assistant', route => route.fulfill({ json: {
    intent: 'tokens', answer: route.request().postDataJSON().language === 'ta' ? 'உள்நுழையவும்' : 'Sign in for details', items: [],
  } }))
  await page.goto('/assistant')
  await page.getByRole('button', { name: 'Use microphone' }).click()
  await expect(page.getByLabel('Ask a question')).toHaveValue('my token')
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await page.getByRole('button', { name: 'Read answer aloud' }).click()
  expect(await page.evaluate(() => [window.recognitionLocale, window.spokenLocale])).toEqual(['en-IN', 'en-IN'])
  await page.getByRole('button', { name: 'தமிழ்' }).click()
  await page.getByRole('button', { name: 'ஒலிவாங்கியைப் பயன்படுத்தவும்' }).click()
  await expect(page.getByLabel('கேள்வி கேளுங்கள்')).toHaveValue('எனது டோக்கன்')
  await page.getByRole('button', { name: 'கேட்கவும்', exact: true }).click()
  await page.getByRole('button', { name: 'பதிலை உரக்கப் படிக்கவும்' }).click()
  expect(await page.evaluate(() => [window.recognitionLocale, window.spokenLocale])).toEqual(['ta-IN', 'ta-IN'])
})

test('live assistant requires sign-in and answers all four customer topics', async ({ page }) => {
  test.skip(!fixture?.assistant_shop_code, 'Requires disposable booking and distribution data')
  await page.goto('/assistant')
  async function ask(question) {
    await page.getByLabel('Ask a question').fill(question)
    await page.getByRole('button', { name: 'Ask', exact: true }).click()
  }
  const tokenQuestion = 'show my token booking appointment collection qr status'
  await ask(tokenQuestion)
  await expect(page.getByText(/Sign in to see your token/)).toBeVisible()
  await page.getByRole('link', { name: 'Sign in', exact: true }).click()
  await page.getByLabel('Email address').fill(fixture.representative.email)
  await page.getByLabel('Password', { exact: true }).fill(fixture.representative.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/portal\/customer\/assistant$/)
  await ask(tokenQuestion)
  await expect(page.getByText(/Your recent bookings/)).toBeVisible()
  await expect(page.getByRole('listitem').filter({ hasText: fixture.assistant_shop_code })).toBeVisible()
  await ask('my monthly entitlement ration allocation remaining balance')
  await expect(page.getByText(/Remaining 9\.125 kg/)).toBeVisible()
  await page.getByLabel('Shop name, ID, or district (optional)').fill(fixture.assistant_shop_code)
  await ask('what stock is available rice sugar wheat dal inventory')
  await expect(page.getByText(/5\.875 kg/)).toBeVisible()
  await ask('find ration shop address opening hours location nearest shop')
  await expect(page.getByText(fixture.assistant_shop_code, { exact: false })).toBeVisible()
})
