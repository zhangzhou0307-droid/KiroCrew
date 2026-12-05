import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import ExternalOpenFailedNotice from './ExternalOpenFailedNotice'

type Listener = (url: string) => void

function installBridge() {
  const listeners = new Set<Listener>()
  const bridge = {
    onExternalOpenFailed: (cb: Listener) => {
      listeners.add(cb)
      return () => { listeners.delete(cb) }
    },
  }
  ;(window as unknown as { electronAPI?: unknown }).electronAPI = bridge
  return { fail: (url: string) => act(() => { for (const cb of listeners) cb(url) }), listeners }
}

afterEach(() => {
  delete (window as unknown as { electronAPI?: unknown }).electronAPI
})

describe('ExternalOpenFailedNotice', () => {
  it('renders nothing in a plain browser, with no desktop bridge', () => {
    render(<ExternalOpenFailedNotice />)
    expect(screen.queryByTestId('external-open-failed')).toBeNull()
  })

  it('shows the refused link itself, and closes on its close control', () => {
    const { fail } = installBridge()
    render(<ExternalOpenFailedNotice />)
    expect(screen.queryByTestId('external-open-failed')).toBeNull()
    fail('https://portal.example.com/start/#/device?user_code=ABCD-EFGH')
    expect(screen.getByRole('alert')).toHaveTextContent("Couldn't open your browser")
    expect(screen.getByRole('link', { name: 'https://portal.example.com/start/#/device?user_code=ABCD-EFGH' })).toHaveAttribute(
      'href',
      'https://portal.example.com/start/#/device?user_code=ABCD-EFGH',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByTestId('external-open-failed')).toBeNull()
  })

  it('keeps one notice: a newer failure replaces the link', () => {
    const { fail } = installBridge()
    render(<ExternalOpenFailedNotice />)
    fail('https://a.example.com/')
    fail('https://b.example.com/')
    expect(screen.getAllByTestId('external-open-failed')).toHaveLength(1)
    expect(screen.getByTestId('external-open-failed-url')).toHaveTextContent('https://b.example.com/')
  })

  it('stops listening when it unmounts', () => {
    const { listeners } = installBridge()
    const view = render(<ExternalOpenFailedNotice />)
    expect(listeners.size).toBe(1)
    view.unmount()
    expect(listeners.size).toBe(0)
  })
})
