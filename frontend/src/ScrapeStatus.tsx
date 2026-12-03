import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type ScrapeRun } from './api'
import { timeAgo } from './format'

type Props = { onFinished: () => void }

/** Last-scrape info plus a Refresh button that starts a scrape and polls progress. */
export function ScrapeStatus({ onFinished }: Props) {
  const [run, setRun] = useState<ScrapeRun | null>(null)
  const [error, setError] = useState('')
  const status = run?.status
  const prevStatus = useRef(status)

  const load = useCallback(
    () =>
      api.latestScrape().then(
        (latest) => {
          setRun(latest)
          setError('')
        },
        (e: Error) => setError(e.message),
      ),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  // Poll while a scrape is running.
  useEffect(() => {
    if (status !== 'running') return
    const t = window.setInterval(load, 1000)
    return () => window.clearInterval(t)
  }, [status, load])

  useEffect(() => {
    if (prevStatus.current === 'running' && status !== 'running') onFinished()
    prevStatus.current = status
  }, [status, onFinished])

  const refresh = async () => {
    try {
      setRun(await api.startScrape())
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const running = run?.status === 'running'
  const pct = run && run.companies_total ? Math.round((run.companies_done / run.companies_total) * 100) : 0
  const errorCount = run ? Object.keys(run.errors).length : 0

  return (
    <div className="scrape-status">
      {error && <span className="error-text">{error}</span>}
      {running ? (
        <div className="progress" title={`${run.companies_done} of ${run.companies_total} companies`}>
          <div className="progress-bar" style={{ width: `${pct}%` }} />
          <span>
            Scraping {run.companies_done}/{run.companies_total} · {run.jobs_new} new
          </span>
        </div>
      ) : (
        <span className="muted">
          {run ? (
            <>
              Updated {timeAgo(run.finished_at ?? run.started_at)}
              {run.status === 'done' && ` · ${run.jobs_new} new, ${run.jobs_closed} closed`}
              {run.status === 'failed' && ' · failed'}
              {errorCount > 0 && (
                <span className="warn" title={Object.entries(run.errors).map(([k, v]) => `${k}: ${v}`).join('\n')}>
                  {' '}
                  · {errorCount} board error{errorCount > 1 ? 's' : ''}
                </span>
              )}
            </>
          ) : (
            'Never scraped'
          )}
        </span>
      )}
      <button className="btn primary" onClick={refresh} disabled={running}>
        {running ? 'Refreshing…' : 'Refresh'}
      </button>
    </div>
  )
}
