import { safeHref } from '../utils/safeHref'

/**
 * An external page's address shown as the address itself, under the control
 * that opens it. A press can open nothing in places the page does not control
 * (a popup blocker on an open that follows an await, the desktop app's hand-off
 * to the OS browser failing, an embedded web view dropping `target="_blank"`),
 * so the person is always left a link to open, select or copy.
 *
 * Only an http(s) address becomes a link (`safeHref`); anything else is plain
 * text. `wrap` breaks a short address across lines; a long one (an OAuth URL
 * with its query) stays on one line and scrolls, and selecting it copies all of it.
 */
export default function ShownLink({ url, wrap = false, className = '', testId }: {
  url: string
  wrap?: boolean
  className?: string
  testId?: string
}) {
  const href = safeHref(url)
  const shape = wrap ? 'break-all' : 'block max-w-full overflow-x-auto whitespace-nowrap'
  if (!href) {
    return <code className={`${shape} font-mono text-[12px] text-text-strong ${className}`} data-testid={testId}>{url}</code>
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      data-testid={testId}
      className={`${shape} font-mono text-[12px] text-muted underline underline-offset-2 hover:text-text focus-ring ${className}`}
    >
      {url}
    </a>
  )
}
