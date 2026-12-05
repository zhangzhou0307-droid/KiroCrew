import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { i18nT } from '../i18n/t'
import ShownLink from './ShownLink'

/**
 * The desktop app's word that the OS refused to open a link this page asked
 * for (`electron/external-scheme.js`, `openExternalSafely`). Without it a press
 * on such a link opened nothing and said nothing. The notice names the failure
 * and shows the link itself, to open or copy.
 *
 * One at a time: a newer failure replaces the shown link. It goes when the
 * person closes it. A plain browser has no bridge, so this renders nothing there.
 */
export default function ExternalOpenFailedNotice() {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    const subscribe = typeof window !== 'undefined' ? window.electronAPI?.onExternalOpenFailed : undefined
    if (!subscribe) return
    return subscribe(next => setUrl(next))
  }, [])
  if (!url) return null
  return (
    <div
      role="alert"
      data-testid="external-open-failed"
      className="fixed bottom-4 left-1/2 z-[120] flex w-[min(28rem,calc(100%-2rem))] -translate-x-1/2 items-start gap-2 rounded-lg border border-border bg-card px-3 py-2.5 shadow-xl"
    >
      <div className="min-w-0 flex-1">
        <p className="m-0 text-[13px] font-semibold text-text-strong">{i18nT('components.externalOpenFailed.title')}</p>
        <ShownLink url={url} className="mt-1" testId="external-open-failed-url" />
      </div>
      <button
        type="button"
        aria-label={i18nT('app.close')}
        onClick={() => setUrl(null)}
        className="shrink-0 rounded-md p-1 text-muted hover:bg-bg-hover hover:text-text focus-ring"
        data-testid="external-open-failed-close"
      >
        <X size={14} aria-hidden="true" />
      </button>
    </div>
  )
}
