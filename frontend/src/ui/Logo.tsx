/** One line of ink that becomes a letter, and the highlighter next to it. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} aria-hidden className="shrink-0">
      <rect width="32" height="32" rx="9" className="fill-chart-done" />
      <rect x="17" y="21.5" width="8" height="4.6" rx="1.4" fill="#ffe45c" />
      <path
        d="M10.5 25V8.5h6.2a5 5 0 0 1 0 10h-6.2"
        fill="none"
        stroke="#fff"
        strokeWidth="3.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
