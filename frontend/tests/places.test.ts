import { expect, it } from 'vitest'
import { placesOf } from '../src/features/approvals/places'

const find = (text: string, value: unknown) =>
  placesOf(text, [{ key: 'value', value }]).map(({ from, to }) => text.slice(from, to))

it.each([
  ['Total to pay 2.056,31', 2056.31, '2.056,31'],
  ['Total to pay 2,056.31', '2056.31', '2,056.31'],
  ['Total to pay 2 056.31', 2056.31, '2 056.31'],
  ['Net 890,00', 890, '890,00'],
  ['VAT 169,10', 169.1, '169,10'],
  ['Invoice date: 12 November 2026', '2026-11-12', '12 November 2026'],
  ['Invoice date: Nov 12, 2026', '2026-11-12', 'Nov 12, 2026'],
  ['Data fattura 12/11/2026', '2026-11-12', '12/11/2026'],
  ['Data: 12 novembre 2026', '2026-11-12', '12 novembre 2026'],
  ['Fatura tarihi: 5 Ağustos 2026', '2026-08-05', '5 Ağustos 2026'],
  ['Supplier: Aurora\nCarta S.r.l.', 'Aurora Carta S.r.l.', 'Aurora\nCarta S.r.l.'],
])('finds a value that is written in another way: %s', (text, value, words) => {
  expect(find(text, value)).toEqual([words])
})

it.each([
  ['a part of a longer number', 'Total 12.056,31', 2056.31],
  ['a part of a longer word', 'EUROPE', 'EUR'],
  ['another day', '11 November 2026', '2026-11-12'],
  ['a value without words', 'nothing', null],
  ['a list', 'a, b', ['a', 'b']],
])('does not find %s', (_, text, value) => {
  expect(find(text, value)).toEqual([])
})

it('takes the characters of a value as they are, never as a pattern', () => {
  expect(find('a.b*c (d) $1', '.*')).toEqual([])
  expect(find('Pay (d) $1 now', '(d) $1')).toEqual(['(d) $1'])
})

it('gives overlapping words to the longer value and keeps the order of the text', () => {
  const text = 'Aurora Carta S.r.l., Aurora'
  const places = placesOf(text, [
    { key: 'short', value: 'Aurora' },
    { key: 'long', value: 'Aurora Carta S.r.l.' },
  ])
  expect(places.map(({ key, from }) => [key, from])).toEqual([
    ['long', 0],
    ['short', 21],
  ])
})
