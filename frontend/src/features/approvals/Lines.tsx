import { useLayoutEffect, useState } from 'react'
import type { RefObject } from 'react'

interface Line {
  key: string
  onPaper: string
  onDesk: string
  end: { x: number; y: number }
}

/**
 * Lines from the words in the document to the same values beside it. They are only drawn where both
 * stand next to each other, and only for words that can be seen. A screen reader has the legend.
 */
export function Lines({ area }: { area: RefObject<HTMLElement | null> }) {
  const [lines, setLines] = useState<Line[]>([])

  useLayoutEffect(() => {
    const box = area.current
    const paper = box?.querySelector<HTMLElement>('[data-paper]')
    if (!box || !paper) return
    const draw = () => {
      const origin = box.getBoundingClientRect()
      const sheet = paper.getBoundingClientRect()
      const next: Line[] = []
      for (const value of box.querySelectorAll<HTMLElement>('[data-value]')) {
        const key = value.dataset.value ?? ''
        const word = [...paper.querySelectorAll<HTMLElement>('[data-place]')].find(
          (item) => item.dataset.place === key,
        )
        if (!word) continue
        const from = [...word.getClientRects()].at(-1)
        const to = (value.firstElementChild ?? value).getBoundingClientRect()
        if (!from || to.left < sheet.right) continue
        const y1 = from.top + from.height / 2
        if (y1 < sheet.top + 8 || y1 > sheet.bottom - 8) continue
        const x1 = from.right + 4 - origin.left
        const edge = sheet.right - origin.left
        const x2 = to.left - 12 - origin.left
        const y2 = to.top + 23 - origin.top
        const y = y1 - origin.top
        const bend = (x2 - edge) / 2
        next.push({
          key,
          onPaper: `M${x1} ${y}H${edge}`,
          onDesk: `M${edge} ${y}C${edge + bend} ${y} ${x2 - bend} ${y2} ${x2} ${y2}`,
          end: { x: x2, y: y2 },
        })
      }
      setLines(next)
    }
    draw()
    const sizes = new ResizeObserver(draw)
    sizes.observe(box)
    sizes.observe(paper)
    paper.addEventListener('scroll', draw, { passive: true })
    if ('fonts' in document) void document.fonts.ready.then(draw)
    return () => {
      sizes.disconnect()
      paper.removeEventListener('scroll', draw)
    }
  }, [area])

  return (
    <svg aria-hidden className="pointer-events-none absolute inset-0 size-full max-xl:hidden">
      {lines.map(({ key, onPaper, onDesk, end }) => (
        <g key={key} fill="none">
          <path
            d={onPaper}
            stroke="#a88a00"
            strokeWidth="1.6"
            strokeDasharray="1 5"
            strokeLinecap="round"
          />
          <path d={onDesk} className="stroke-marker" strokeWidth="1.5" />
          <circle cx={end.x} cy={end.y} r="2.6" className="fill-marker" />
        </g>
      ))}
    </svg>
  )
}
