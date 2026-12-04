import { useEffect, useRef, useState } from 'react'
import { api, emptyFilters, filtersToParams, paramsToFilters, type Facets, type Job, type JobFilters, type Page } from './api'
import { formatDate, timeAgo } from './format'

const PAGE_SIZE = 50

function toggle(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}

export function JobsPage({ reloadKey }: { reloadKey: number }) {
  const [filters, setFilters] = useState<JobFilters>(() => paramsToFilters(new URLSearchParams(location.search)))
  const [query, setQuery] = useState(filters.q)
  const queryTimer = useRef<number | undefined>(undefined)
  const [page, setPage] = useState<Page<Job> | null>(null)
  const [facets, setFacets] = useState<Facets | null>(null)
  const [loadedKey, setLoadedKey] = useState('')
  const [error, setError] = useState('')
  const requestKey = `${filtersToParams(filters)}#${reloadKey}`
  const loading = loadedKey !== requestKey

  const update = (patch: Partial<JobFilters>) => setFilters((f) => ({ ...f, page: 1, ...patch }))

  const onQueryChange = (value: string) => {
    setQuery(value)
    window.clearTimeout(queryTimer.current)
    queryTimer.current = window.setTimeout(() => update({ q: value }), 300)
  }

  // Keep the URL shareable / reload-safe.
  useEffect(() => {
    const qs = filtersToParams(filters).toString()
    const url = `${location.pathname}${qs ? `?${qs}` : ''}${location.hash}`
    if (url !== `${location.pathname}${location.search}${location.hash}`) history.replaceState(null, '', url)
  }, [filters])

  useEffect(() => {
    const ctrl = new AbortController()
    Promise.all([api.jobs(filters, ctrl.signal), api.facets(filters, ctrl.signal)])
      .then(([p, f]) => {
        setPage(p)
        setFacets(f)
        setError('')
      })
      .catch((e: Error) => {
        if (e.name !== 'AbortError') setError(e.message)
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoadedKey(requestKey)
      })
    return () => ctrl.abort()
  }, [filters, requestKey])

  // Optimistically sets/clears a timestamp on a row, then saves it and refreshes the counts.
  // The row stays in the list until the next reload, so an archived job can be restored right away.
  const setFlag = async (job: Job, field: 'applied_at' | 'archived_at', on: boolean) => {
    if (Boolean(job[field]) === on) return
    const patch = (value: string | null) =>
      setPage((p) => p && { ...p, results: p.results.map((j) => (j.id === job.id ? { ...j, [field]: value } : j)) })
    patch(on ? new Date().toISOString() : null)
    try {
      const saved = await (field === 'applied_at' ? api.markApplied : api.markArchived)(job.id, on)
      patch(saved[field])
      setFacets(await api.facets(filters))
    } catch (e) {
      patch(job[field])
      setError((e as Error).message)
    }
  }
  const setApplied = (job: Job, on: boolean) => setFlag(job, 'applied_at', on)
  const setArchived = (job: Job, on: boolean) => setFlag(job, 'archived_at', on)
  // Matches the backend default: the Applied view includes archived applications.
  const archivedDefault = filters.applied === 'yes' ? 'all' : 'no'

  const reset = () => {
    window.clearTimeout(queryTimer.current)
    setQuery('')
    setFilters(emptyFilters)
  }
  const pages = page ? Math.max(1, Math.ceil(page.count / PAGE_SIZE)) : 1
  const isFiltered = filtersToParams({ ...filters, page: 1 }).toString() !== ''

  return (
    <div className="jobs-layout">
      <aside className="filters">
        <input
          className="search"
          type="search"
          placeholder="Search title, company, team…"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
        />

        <section>
          <h3>Location</h3>
          <div className="segmented">
            {(facets?.location ?? [{ value: '', label: 'Berlin or remote', count: 0 }]).map((l) => (
              <button
                key={l.value}
                className={filters.location === l.value ? 'active' : ''}
                onClick={() => update({ location: l.value })}
              >
                {l.value === '' ? 'All' : l.value === 'remote' ? 'Remote DE' : l.label} <span className="count">{l.count}</span>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h3>My applications</h3>
          <div className="segmented">
            {(facets?.applied ?? []).map((a) => (
              <button
                key={a.value}
                className={filters.applied === a.value ? 'active' : ''}
                onClick={() => update({ applied: a.value })}
              >
                {a.label} <span className="count">{a.count}</span>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h3>Archived</h3>
          <div className="segmented">
            {(facets?.archived ?? []).map((a) => (
              <button
                key={a.value}
                className={(filters.archived || archivedDefault) === a.value ? 'active' : ''}
                onClick={() => update({ archived: a.value === archivedDefault ? '' : a.value })}
              >
                {a.label} <span className="count">{a.count}</span>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h3>
            Role
            {filters.role_category.length > 0 && (
              <button className="link" onClick={() => update({ role_category: [] })}>
                clear
              </button>
            )}
          </h3>
          <div className="chips">
            {facets?.role_category.map((c) => (
              <button
                key={c.value}
                className={`chip ${filters.role_category.includes(c.value) ? 'active' : ''}`}
                disabled={c.count === 0 && !filters.role_category.includes(c.value)}
                onClick={() => update({ role_category: toggle(filters.role_category, c.value) })}
              >
                {c.label} <span className="count">{c.count}</span>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h3>
            Seniority
            {filters.seniority.length > 0 && (
              <button className="link" onClick={() => update({ seniority: [] })}>
                clear
              </button>
            )}
          </h3>
          <div className="chips">
            {facets?.seniority.map((s) => (
              <button
                key={s.value}
                className={`chip ${filters.seniority.includes(s.value) ? 'active' : ''}`}
                disabled={s.count === 0 && !filters.seniority.includes(s.value)}
                onClick={() => update({ seniority: toggle(filters.seniority, s.value) })}
              >
                {s.label} <span className="count">{s.count}</span>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h3>Company</h3>
          <select
            value={filters.company[0] ?? ''}
            onChange={(e) => update({ company: e.target.value ? [e.target.value] : [] })}
          >
            <option value="">All companies</option>
            {facets?.company.map((c) => (
              <option key={c.value} value={String(c.value)}>
                {c.label} ({c.count})
              </option>
            ))}
          </select>
        </section>

        <section>
          <h3>First seen</h3>
          <select value={filters.since_days} onChange={(e) => update({ since_days: e.target.value })}>
            <option value="">Any time</option>
            <option value="1">Last 24 hours</option>
            <option value="3">Last 3 days</option>
            <option value="7">Last 7 days</option>
            <option value="14">Last 14 days</option>
            <option value="30">Last 30 days</option>
          </select>
        </section>

        <section>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={filters.active === 'all'}
              onChange={(e) => update({ active: e.target.checked ? 'all' : 'true' })}
            />
            Include closed postings
          </label>
        </section>

        {isFiltered && (
          <button className="btn" onClick={reset}>
            Reset filters
          </button>
        )}
      </aside>

      <main className="results">
        <div className="results-header">
          <span>
            {page ? (
              <>
                <strong>{page.count}</strong> job{page.count === 1 ? '' : 's'}
              </>
            ) : (
              ' '
            )}
            {loading && <span className="muted"> · loading…</span>}
          </span>
          <label>
            Sort{' '}
            <select value={filters.ordering} onChange={(e) => update({ ordering: e.target.value })}>
              <option value="newest">Newest first</option>
              <option value="posted">Posting date</option>
              <option value="applied">Applied date</option>
              <option value="archived">Archived date</option>
              <option value="company">Company</option>
              <option value="title">Title</option>
            </select>
          </label>
        </div>

        {error && <div className="alert">Could not load jobs: {error}</div>}

        {page && page.results.length === 0 && !loading && (
          <div className="empty">
            No jobs match these filters.
            {page.count === 0 && !isFiltered && ' Click Refresh to scrape the company boards.'}
          </div>
        )}

        <ul className="job-list">
          {page?.results.map((job) => (
            <JobRow key={job.id} job={job} onApplied={setApplied} onArchived={setArchived} />
          ))}
        </ul>

        {pages > 1 && (
          <div className="pagination">
            <button className="btn" disabled={filters.page <= 1} onClick={() => setFilters({ ...filters, page: filters.page - 1 })}>
              ← Previous
            </button>
            <span>
              Page {filters.page} of {pages}
            </span>
            <button
              className="btn"
              disabled={filters.page >= pages}
              onClick={() => setFilters({ ...filters, page: filters.page + 1 })}
            >
              Next →
            </button>
          </div>
        )}
      </main>
    </div>
  )
}

function isNew(job: Job) {
  return Date.now() - new Date(job.first_seen_at).getTime() < 2 * 86400 * 1000
}

type RowProps = {
  job: Job
  onApplied: (job: Job, applied: boolean) => void
  onArchived: (job: Job, archived: boolean) => void
}

function JobRow({ job, onApplied, onArchived }: RowProps) {
  const applied = Boolean(job.applied_at)
  const archived = Boolean(job.archived_at)
  // Opening the application page counts as applying (left or middle click).
  const markOnOpen = () => onApplied(job, true)
  return (
    <li className={`job ${job.is_active ? '' : 'closed'} ${applied ? 'applied' : ''} ${archived ? 'archived' : ''}`}>
      <div className="job-main">
        <div className="job-title">
          <a href={job.apply_url} target="_blank" rel="noopener noreferrer">
            {job.title}
          </a>
          {applied && (
            <span className="badge applied" title={`Applied ${new Date(job.applied_at!).toLocaleString()}`}>
              ✓ Applied {formatDate(job.applied_at)}
            </span>
          )}
          {archived && (
            <span className="badge archived" title={`Archived ${new Date(job.archived_at!).toLocaleString()}`}>
              archived {formatDate(job.archived_at)}
            </span>
          )}
          {!applied && !archived && isNew(job) && job.is_active && <span className="badge new">new</span>}
          {!job.is_active && <span className="badge closed">closed</span>}
        </div>
        <div className="job-meta">
          <a className="company" href={job.company.careers_url} target="_blank" rel="noopener noreferrer">
            {job.company.name}
          </a>
          {job.is_berlin && <span className="badge berlin">Berlin</span>}
          {job.is_remote_de && <span className="badge remote">Remote DE</span>}
          <span className="badge cat">{job.role_category_label}</span>
          {job.seniority && <span className="badge level">{job.seniority_label}</span>}
          {job.department && <span className="muted">{job.department}</span>}
        </div>
        {job.location_raw && <div className="job-location muted">{job.location_raw}</div>}
      </div>
      <div className="job-side">
        <a
          className={`btn ${applied ? '' : 'primary'}`}
          href={job.apply_url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={markOnOpen}
          onAuxClick={(e) => e.button === 1 && markOnOpen()}
        >
          {applied ? 'Open again ↗' : 'Apply ↗'}
        </a>
        <button className="link small" onClick={() => onApplied(job, !applied)}>
          {applied ? 'undo applied' : 'mark as applied'}
        </button>
        <button
          className="link small"
          title={archived ? 'Show this job in the list again' : 'Not a fit: hide it from the list'}
          onClick={() => onArchived(job, !archived)}
        >
          {archived ? 'unarchive' : 'archive'}
        </button>
        <span className="muted small" title={`First seen ${formatDate(job.first_seen_at)}`}>
          seen {timeAgo(job.first_seen_at)}
        </span>
        {job.posted_at && <span className="muted small">posted {formatDate(job.posted_at)}</span>}
      </div>
    </li>
  )
}
