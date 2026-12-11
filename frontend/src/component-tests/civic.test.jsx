import { render, screen, within, cleanup } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import { LanguageProvider } from '../context/language'
import { OTPInput, StatusBadge } from '../components/ui'
import { DataTable, QueueTracker, SlotPicker, TokenTicket } from '../components/domain/ServiceComponents'

afterEach(cleanup)
const shown = element => render(<LanguageProvider>{element}</LanguageProvider>)
const slot = { id: 'one', starts_at: '2026-12-11T08:00:00Z', ends_at: '2026-12-11T09:00:00Z', available: 2 }
const token = { ...slot, token_number: 'FPS-016', shop_name: 'Harbour shop', status: 'WAITING' }

test('token status includes the readable label and visual token state', () => {
  shown(<StatusBadge status="NOW_SERVING" />)
  expect(screen.getByText('Now serving')).toHaveAttribute('data-token', 'NOW_SERVING')
})

test('OTP accepts a pasted six-digit value through one accessible input', async () => {
  shown(<form><label htmlFor="test-otp">Verification code</label><OTPInput id="test-otp" name="code" /></form>)
  const input = screen.getByRole('textbox', { name: 'Verification code' })
  const user = userEvent.setup()
  await user.click(input)
  await user.paste('12 3456')
  expect(input).toHaveValue('123456')
  expect(new FormData(input.form).get('code')).toBe('123456')
})

test('slot picker disables full slots and returns the selected real slot identifier', async () => {
  const onSelect = vi.fn()
  shown(<SlotPicker items={[slot, { ...slot, id: 'two', available: 0 }]} selected="" onSelect={onSelect} />)
  const [available, full] = screen.getAllByRole('radio')
  expect(full).toBeDisabled()
  await userEvent.click(available)
  expect(onSelect).toHaveBeenCalledWith('one')
})

test('data table exposes a labelled scroll region, column heading, and rows', () => {
  shown(<DataTable label="Distribution"><thead><tr><th scope="col">Commodity</th></tr></thead>
    <tbody><tr><td>Rice</td></tr></tbody></DataTable>)
  const region = screen.getByRole('region', { name: 'Distribution' })
  expect(region).toHaveAttribute('tabindex', '0')
  expect(within(region).getByRole('columnheader', { name: 'Commodity' })).toBeVisible()
})

test('ticket presents the supplied token, shop, and status', () => {
  shown(<TokenTicket booking={token} />)
  expect(screen.getByRole('heading', { name: 'FPS-016' })).toBeVisible()
  expect(screen.getByText('Harbour shop')).toBeVisible()
  expect(screen.getByText('Waiting')).toBeVisible()
})

test('queue tracker announces position and derives the number of people ahead', () => {
  shown(<QueueTracker data={{ own_token: token, position: 3, waiting_count: 5 }} />)
  expect(screen.getByRole('status')).toHaveTextContent('People ahead 2')
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '3')
})
