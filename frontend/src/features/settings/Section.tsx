import type { ReactNode } from 'react'

/** A title with a note on the left, the content on the right. On a phone one below the other. */
export function Section({
  title,
  note,
  children,
}: {
  title: string
  note?: ReactNode
  children: ReactNode
}) {
  return (
    <section
      aria-label={title}
      className="grid gap-x-12 gap-y-4 border-t border-rule py-8 first:border-0 first:pt-0 md:grid-cols-[14rem_minmax(0,1fr)]"
    >
      <div>
        <h2 className="text-[1.0625rem]">{title}</h2>
        {note && <p className="mt-1 text-small wrap-anywhere text-ink-soft">{note}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  )
}
