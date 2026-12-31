import { screen, within } from '@testing-library/react'
import axe from 'axe-core'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { count, formatAmount, formatDate, formatDuration, humanise } from '../src/format'
import { applyLanguage, readLanguage, saveLanguage, t } from '../src/i18n'
import { fromChecks, fromServer } from '../src/i18n/server'
import { inTurkish } from '../src/i18n/templates'
import { tr } from '../src/i18n/tr'
import { slug } from '../src/workflow/edit'
import { open, problem, signedIn } from './app'
import { approval, graph, run, shown, similar, step } from './data'

const signedOut = {
  'GET /api/v1/auth/me': problem(401, 'Sign in to continue.', { code: 'NOT_SIGNED_IN' }),
}
const browser = (...languages: string[]) =>
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(languages)

beforeEach(() => {
  localStorage.clear()
})
afterEach(() => {
  vi.restoreAllMocks()
  applyLanguage('en')
})

test('the browser decides until somebody has chosen a language', () => {
  browser('it-IT', 'tr-TR', 'en-US')
  expect(readLanguage()).toBe('tr')
  browser('it-IT')
  expect(readLanguage()).toBe('en')
  saveLanguage('tr')
  expect(readLanguage()).toBe('tr')
})

test('the language can be changed before signing in, and the form keeps what was typed', async () => {
  const { user, container } = open('/', signedOut)
  await user.type(await screen.findByLabelText('Email'), 'olive@example.test')
  await user.click(screen.getByRole('button', { name: 'Türkçe' }))

  expect(screen.getByLabelText('E-posta')).toHaveValue('olive@example.test')
  expect(screen.getByRole('button', { name: 'Giriş yap' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Türkçe' })).toHaveFocus()
  expect(document.documentElement).toHaveAttribute('lang', 'tr')
  expect(document.title).toBe('Giriş yap | Paperline')
  expect(localStorage.getItem('paperline.language')).toBe('tr')
  const result = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } })
  expect(result.violations).toEqual([])

  await user.click(screen.getByRole('button', { name: 'English' }))
  expect(screen.getByRole('button', { name: 'Sign in' })).toBeVisible()
  expect(document.documentElement).toHaveAttribute('lang', 'en')
})

test('the language is in the settings of every account', async () => {
  const { user } = open('/settings', { 'GET /api/v1/auth/me': signedIn('approver') })
  await user.click(await screen.findByRole('button', { name: 'Türkçe' }))
  expect(screen.getByRole('heading', { name: 'Ayarlar' })).toBeVisible()
  expect(screen.getByRole('link', { name: /Onaylar/ })).toBeVisible()
})

test('every Turkish text has the same gaps as the English one', () => {
  const gaps = (text: string) => [...text.matchAll(/\{\w+\}/g)].map(String).sort()
  for (const [english, turkish] of Object.entries(tr)) {
    expect(turkish, english).not.toBe('')
    expect(gaps(turkish), english).toEqual(gaps(english))
  }
})

test('dates, numbers and counted things follow the language', () => {
  const numbers = () => [formatAmount(2056.31), formatDate('2026-11-12T12:00'), count(3, 'run')]
  expect(numbers()).toEqual(['2,056.31', '12 November 2026', '3 runs'])
  expect(t('Start@kind')).toBe('Start')
  applyLanguage('tr')
  expect(numbers()).toEqual(['2.056,31', '12 Kasım 2026', '3 işlem'])
  expect(formatDuration(1500)).toBe('1,5\u00a0sn')
  expect(t('Start@kind')).toBe('Başlangıç')
  expect(humanise('due_date')).toBe('Son ödeme tarihi')
  expect(humanise('iptal_nedeni')).toBe('İptal nedeni')
  expect(humanise('invoice_total')).toBe('Invoice total')
})

test('known sentences of the server are said in Turkish, all others stay', () => {
  const missing = '“Read”: Nothing follows after “All checks pass”.'
  expect(fromServer(missing)).toBe(missing)
  applyLanguage('tr')
  expect(fromServer('This run has already ended.')).toBe('Bu işlem zaten sona erdi.')
  expect(fromServer(missing)).toBe('“Read”: “Tümü başarılı” çıkışından sonra adım yok.')
  // A case of a branch has the name that a person gave it.
  expect(fromServer('“Route”: Nothing follows after “Open”.')).toContain('“Open”')
  expect(fromServer('Books answered with status 503.')).toContain('503')
  expect(fromServer('Something nobody has translated.')).toBe('Something nobody has translated.')
  expect(
    fromChecks(
      'Ask Olive first. “net amount” + “vat amount” is 1950.00, but “total amount” is 2050.00. “iban” is missing.',
    ),
  ).toBe(
    'Ask Olive first. “net tutar” + “KDV tutarı” toplamı 1950.00, ancak “toplam tutar” alanındaki değer 2050.00. “IBAN” eksik.',
  )
})

test('values of a document stay as they are, only the result of the rules is translated', async () => {
  applyLanguage('tr')
  const passed = 'All checks passed.'
  open('/approvals/a1', {
    'GET /api/v1/auth/me': signedIn('approver'),
    'GET /api/v1/approvals/a1': approval({
      fields: [
        shown({ key: 'summary', label: 'Kontrollerin özeti', value: passed }),
        shown({ key: 'title', label: 'Başlık', value: passed, from_ai: true }),
        shown({ key: 'total_amount', label: 'Toplam', value: '2056.31', from_ai: true }),
      ],
    }),
  })
  expect(await screen.findByText('Tüm kontroller başarılı.')).toBeVisible()
  expect(screen.getByText(passed).closest('mark')).not.toBeNull()
  expect(screen.getByText('2056.31').closest('mark')).not.toBeNull()
})

test('an earlier approval of the same case is explained in Turkish', async () => {
  applyLanguage('tr')
  const { user } = open('/approvals/a1', {
    'GET /api/v1/auth/me': signedIn('approver'),
    'GET /api/v1/approvals/a1': approval({
      fields: [
        shown({ key: 'supplier', label: 'Tedarikçi', value: 'Aurora', from_ai: true }),
        shown({ key: 'invoice_number', label: 'Fatura no', value: '118', from_ai: true }),
        shown({ key: 'result', label: 'Sonuç', value: '“iban” is missing.', failed_check: true }),
      ],
      unique_by: ['supplier', 'invoice_number'],
      compared: true,
      similar: [
        similar({ effects: ['saved', 'may_be_sent'] }),
        similar({ approval_id: 'a2', run_id: 'r2', status: 'pending', needs_confirmation: false }),
      ],
    }),
  })
  const warning = await screen.findByRole('region', {
    name: 'Bu içerik daha önce bir kez onaylandı',
  })
  expect(warning).toHaveTextContent('Dosya farklı, “Tedarikçi” ve “Fatura no” aynı.')
  expect(warning).toHaveTextContent('Onaylayan: Sam Example')
  expect(warning).toHaveTextContent('Değerler kaydedildi ve gönderilmiş olabilir.')
  expect(screen.getByText(/tarihinden beri karar bekliyor/)).toBeVisible()
  expect(screen.getByText('“IBAN” eksik.')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Bu değerleri onayla' }))
  expect(screen.getByText('Neden yeniden onay verdiğinizi yazın.')).toBeVisible()
  expect(document.body).not.toHaveTextContent(/approved|earlier|again|Same/)
})

test('a failed run explains itself in Turkish and keeps the names of its steps', async () => {
  applyLanguage('tr')
  const error = { error_message: 'The stored file no longer exists.', error_code: 'DOCUMENT_LOST' }
  const { container } = open('/runs/r1', {
    'GET /api/v1/runs/r1': run({
      status: 'failed',
      error_node_id: 'start',
      ...error,
      nodes: [step({ status: 'failed', ...error })],
    }),
  })
  expect(await screen.findByText('Başarısız olan adım: Request.')).toBeVisible()
  expect(within(container).getAllByText(/Saklanan dosya artık mevcut değil\./)).not.toHaveLength(0)
  expect(container).not.toHaveTextContent('stored file')
})

test('Turkish names make plain keys', () => {
  expect(slug('Son ödeme günü (İĞŞÇ ı)', [])).toBe('son_odeme_gunu_igsc_i')
})

test('an example keeps its keys and its rules in Turkish', () => {
  const template = { key: 'support-triage', name: 'Support', description: '', graph }
  const result = inTurkish(template)
  expect(result.name).toBe('Destek taleplerini sınıflandırma')
  expect(result.graph.nodes?.[0]).toMatchObject({
    name: 'Yeni talep',
    config: { fields: [{ key: 'message', label: 'Mesaj' }, { key: 'amount' }] },
  })
  expect(result.graph.edges).toEqual(graph.edges)
  expect(inTurkish({ ...template, key: 'unknown' }).name).toBe('Support')
})

test('a run repeats the results of its rules in Turkish, whatever their fields are called', async () => {
  applyLanguage('tr')
  const { user } = open('/runs/r1', {
    'GET /api/v1/runs/r1': run({
      nodes: [
        step({
          node_id: 'rules',
          name: 'Kurallar',
          type: 'validate',
          output: { summary: 'All checks passed.' },
        }),
        step({
          node_id: 'person',
          name: 'Karar',
          type: 'approval',
          output: {
            decision: 'approved',
            values: { ozet: 'All checks passed.', check_note: '“iban” is missing.' },
          },
        }),
      ],
    }),
  })
  await user.click(await screen.findByRole('button', { name: /Karar/ }))
  const detail = within(screen.getByRole('region', { name: 'Karar' }))
  expect(detail.getByText('Tüm kontroller başarılı.')).toBeVisible()
  expect(detail.getByText('“iban” is missing.')).toBeVisible()
})
