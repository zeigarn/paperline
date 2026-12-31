import { Marked } from '../../ui/Value'

const LINES: [string, string][] = [
  ['Recycled paper A4, 80 boxes', '1,640.00'],
  ['Delivery', '45.50'],
]

const VALUES: [string, string][] = [
  ['Net amount', '1,685.50'],
  ['VAT 22%', '370.81'],
  ['Total in EUR', '2,056.31'],
]

/** What the application does, in one picture: values are marked, then a person signs. */
export function Paper() {
  return (
    <div
      aria-hidden
      className="w-[33rem] rotate-[1.6deg] rounded-[0.4rem] bg-sheet px-12 pt-12 pb-10 shadow-float select-none"
    >
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[1.35rem] font-semibold tracking-[-0.02em]">Aurora Carta S.r.l.</p>
          <p className="text-small text-ink-soft">Via dei Tigli 14, 06100 Perugia</p>
        </div>
        <p className="text-right text-small text-ink-soft">
          Invoice
          <span className="mt-0.5 block text-[0.9375rem] font-medium text-ink">
            <Marked turn={3}>2026/0147</Marked>
          </span>
        </p>
      </div>
      <dl className="mt-10 grid grid-cols-2 text-small">
        <div>
          <dt className="text-ink-soft">Date</dt>
          <dd className="mt-0.5 text-[0.9375rem] font-medium">
            <Marked turn={5}>12 November 2026</Marked>
          </dd>
        </div>
        <div>
          <dt className="text-ink-soft">Payable until</dt>
          <dd className="mt-0.5 text-[0.9375rem] font-medium">
            <Marked turn={7}>12 December 2026</Marked>
          </dd>
        </div>
      </dl>
      <ul className="mt-9 border-t border-rule">
        {LINES.map(([name, amount]) => (
          <li key={name} className="flex justify-between border-b border-rule py-2.5">
            <span>{name}</span>
            <span className="tabular-nums">{amount}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-4 ml-auto w-60 space-y-2">
        {VALUES.map(([name, amount], index) => (
          <div key={name} className="flex justify-between">
            <dt className="text-ink-soft">{name}</dt>
            <dd className="font-medium tabular-nums">
              <Marked turn={10 + index * 2}>{amount}</Marked>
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
        <p className="border-t border-rule-strong pt-1.5 text-small text-ink-soft">
          Approved by Alba Approver
        </p>
      </div>
    </div>
  )
}
