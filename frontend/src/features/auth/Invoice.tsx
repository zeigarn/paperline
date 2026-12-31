import { formatAmount, formatDate } from '../../format'
import { t, word } from '../../i18n'
import type { Text } from '../../i18n'
import { Marked } from '../../ui/Value'

const LINES: [Text, number][] = [
  ['Recycled paper A4, 80 boxes', 1640],
  ['Delivery', 45.5],
]

const VALUES: [Text, number][] = [
  ['Net amount', 1685.5],
  ['VAT 22%', 370.81],
  ['Total in EUR', 2056.31],
]

/** What the application does, in one picture: values are marked, then a person signs. */
export function Invoice() {
  return (
    <div
      aria-hidden
      className="paper paper-original w-[35rem] px-14 pt-14 pb-12 font-document text-[0.9375rem] shadow-float! select-none"
    >
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[1.2rem] font-bold">Aurora Carta S.r.l.</p>
          <p className="text-small text-ink-soft">Via dei Tigli 14, 06100 Perugia</p>
        </div>
        <p className="text-right text-small text-ink-soft">
          {t('Invoice')}
          <span className="mt-0.5 block text-[0.9375rem] font-medium text-ink">
            <Marked turn={3}>2026/0147</Marked>
          </span>
        </p>
      </div>
      <dl className="mt-10 grid grid-cols-2 text-small">
        <div>
          <dt className="text-ink-soft">{t('Date')}</dt>
          <dd className="mt-0.5 text-[0.9375rem] font-medium">
            <Marked turn={5}>{formatDate('2026-11-12T12:00')}</Marked>
          </dd>
        </div>
        <div>
          <dt className="text-ink-soft">{t('Payable until')}</dt>
          <dd className="mt-0.5 text-[0.9375rem] font-medium">
            <Marked turn={7}>{formatDate('2026-12-12T12:00')}</Marked>
          </dd>
        </div>
      </dl>
      <ul className="mt-9 border-t border-rule">
        {LINES.map(([name, amount]) => (
          <li key={name} className="flex justify-between border-b border-rule py-2.5">
            <span>{word(name)}</span>
            <span className="tabular-nums">{formatAmount(amount)}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-4 ml-auto w-60 space-y-2">
        {VALUES.map(([name, amount], index) => (
          <div key={name} className="flex justify-between">
            <dt className="text-ink-soft">{word(name)}</dt>
            <dd className="font-medium tabular-nums">
              <Marked turn={10 + index * 2}>{formatAmount(amount)}</Marked>
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-12 w-64">
        <svg viewBox="0 0 256 64" className="-mb-3 block w-full overflow-visible">
          <path
            pathLength={1}
            className="signature"
            d="M14 46c14-6 26-34 34-34 7 0-6 36 1 36 6 0 12-22 18-22 5 0-3 18 3 18 7 0 9-26 15-26 4 0-2 26 4 26 8 0 12-20 19-20 6 0-1 16 6 16s10-14 17-14c5 0 1 12 8 12 12 0 38-10 78-16"
          />
        </svg>
        <p className="border-t border-rule-strong pt-1.5 font-sans text-small text-ink-soft">
          {t('Approved by Alba Approver')}
        </p>
      </div>
    </div>
  )
}
