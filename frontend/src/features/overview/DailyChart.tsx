import { useState } from 'react'
import type { Schemas } from '../../api/client'
import { count, formatDay, formatNumber, formatWeekday } from '../../format'
import { lower, t } from '../../i18n'

type Day = Schemas['Day']

/** From the baseline up. Failures are on top, where the eye finds them. */
const SERIES = [
  { key: 'succeeded', label: 'Finished', color: 'bg-chart-done' },
  { key: 'open', label: 'Not finished', color: 'bg-chart-open' },
  { key: 'cancelled', label: 'Cancelled', color: 'bg-chart-cancelled' },
  { key: 'failed', label: 'Failed', color: 'bg-chart-failed' },
] as const

const totalOf = (day: Day) => SERIES.reduce((sum, { key }) => sum + day[key], 0)

const dayAndDate = ({ day }: Day) =>
  t('{weekday}, {date}', { weekday: formatWeekday(day), date: formatDay(day) })

/** Round steps for the axis: 1, 2 or 5 times a power of ten, and at most four lines. */
export function ticksFor(largest: number): number[] {
  const top = Math.max(largest, 1)
  const power = 10 ** Math.floor(Math.log10(top / 4))
  const step = [1, 2, 5, 10].map((part) => Math.max(1, part * power)).find((s) => top / s <= 4) ?? 1
  const lines = Math.ceil(top / step)
  return Array.from({ length: lines + 1 }, (_, index) => index * step)
}

export function DailyChart({ days }: { days: Day[] }) {
  const [active, setActive] = useState<number | null>(null)
  const ticks = ticksFor(Math.max(...days.map(totalOf)))
  const top = ticks.at(-1) ?? 1
  const day = active === null ? undefined : days[active]
  const shown = SERIES.filter(({ key }) => days.some((item) => item[key] > 0))
  // A few dates are enough to find a day. The others are in the small window and in the table.
  const every = days.length <= 7 ? 1 : days.length <= 30 ? 7 : 14
  const move = (by: number) =>
    setActive((current) =>
      Math.min(
        days.length - 1,
        Math.max(0, (current ?? days.length - 1) + (current === null ? 0 : by)),
      ),
    )

  return (
    <div>
      <ul className="mb-4 flex flex-wrap gap-x-5 gap-y-1 text-small text-ink-soft">
        {shown.map(({ key, label, color }) => (
          <li key={key} className="flex items-center gap-2">
            <span aria-hidden className={`size-2.5 ${color}`} />
            {t(label)}
          </li>
        ))}
      </ul>
      <div
        role="group"
        aria-label={t('Runs per day. Use the arrow keys to read one day after the other.')}
        tabIndex={0}
        className="relative -m-2 grid grid-cols-[2rem_1fr] rounded-xl p-2"
        onKeyDown={(event) => {
          const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
          if (by) {
            event.preventDefault()
            move(by)
          } else if (event.key === 'Escape') setActive(null)
        }}
        onBlur={() => setActive(null)}
        onPointerLeave={() => setActive(null)}
      >
        <div aria-hidden className="relative h-56 text-tiny text-ink-soft tabular-nums">
          {ticks.map((tick) => (
            <span
              key={tick}
              className="absolute left-0 translate-y-1/2"
              style={{ bottom: `${(tick / top) * 100}%` }}
            >
              {formatNumber(tick)}
            </span>
          ))}
        </div>
        <div aria-hidden className="relative h-56">
          {ticks.map((tick) => (
            <span
              key={tick}
              className={`absolute inset-x-0 border-t ${tick === 0 ? 'border-rule-strong' : 'border-rule'}`}
              style={{ bottom: `${(tick / top) * 100}%` }}
            />
          ))}
          <div className="absolute inset-0 flex">
            {days.map((item, index) => (
              <div
                key={item.day}
                onPointerEnter={() => setActive(index)}
                onPointerDown={() => setActive(index)}
                className={`flex h-full min-w-0 flex-1 flex-col-reverse items-center px-px ${index === active ? 'bg-well' : ''}`}
              >
                {SERIES.map(({ key, color }) =>
                  item[key] > 0 ? (
                    <span
                      key={key}
                      style={{ height: `${(item[key] / top) * 100}%` }}
                      className="flex w-full max-w-6 shrink-0 flex-col not-last:pt-0.5 "
                    >
                      <span className={`block grow ${color}`} />
                    </span>
                  ) : null,
                )}
              </div>
            ))}
          </div>
        </div>
        <div
          aria-hidden
          className="col-start-2 flex h-6 items-end text-tiny whitespace-nowrap text-ink-soft"
        >
          {days.map((item, index) => {
            const isShown = (days.length - 1 - index) % every === 0
            return (
              <span key={item.day} className="flex min-w-0 flex-1 justify-center">
                {isShown && (
                  <span>{days.length <= 7 ? formatWeekday(item.day) : formatDay(item.day)}</span>
                )}
              </span>
            )
          })}
        </div>
        {day && active !== null && (
          <div
            className="pointer-events-none absolute -top-2 z-10 w-44 -translate-x-1/2 -translate-y-full rounded-panel bg-sheet px-4 py-3 text-small shadow-float"
            style={{
              left: `clamp(5.5rem, calc(2rem + (100% - 2rem) * ${(active + 0.5) / days.length}), calc(100% - 5.5rem))`,
            }}
          >
            <p className="font-semibold">{dayAndDate(day)}</p>
            {totalOf(day) === 0 && <p className="text-ink-soft">{t('No runs')}</p>}
            {[...SERIES].reverse().map(({ key, label, color }) =>
              day[key] > 0 ? (
                <p key={key} className="flex items-center gap-2">
                  <span className={`size-2.5 ${color}`} />
                  <span className="flex-1 text-ink-soft">{t(label)}</span>
                  <span className="font-medium tabular-nums">{day[key]}</span>
                </p>
              ) : null,
            )}
          </div>
        )}
        <p aria-live="polite" className="sr-only">
          {day &&
            `${dayAndDate(day)}: ${
              SERIES.filter(({ key }) => day[key] > 0)
                .map(({ key, label }) => `${day[key]} ${lower(t(label))}`)
                .join(', ') || t('no runs')
            }`}
        </p>
      </div>
    </div>
  )
}

/** The same numbers as text. Days without runs are left out. */
export function DailyTable({ days }: { days: Day[] }) {
  const busy = days.filter((day) => totalOf(day) > 0).reverse()
  return (
    <div
      className="max-h-72 overflow-y-auto"
      tabIndex={0}
      role="region"
      aria-label={t('Runs per day as a table')}
    >
      <table className="table">
        <caption className="sr-only">
          {t('{days} with runs, the latest first', { days: count(busy.length, 'day') })}
        </caption>
        <thead>
          <tr>
            <th scope="col">{t('Day')}</th>
            {SERIES.map(({ key, label }) => (
              <th key={key} scope="col" className="number">
                {t(label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {busy.map((day) => (
            <tr key={day.day}>
              <td className="whitespace-nowrap">{formatDay(day.day)}</td>
              {SERIES.map(({ key }) => (
                <td key={key} className="number">
                  {day[key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
