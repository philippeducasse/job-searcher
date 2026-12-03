import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, type Company } from './api'
import { timeAgo } from './format'

export function CompaniesPage({ reloadKey }: { reloadKey: number }) {
  const [companies, setCompanies] = useState<Company[] | null>(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')
  const [onlyProblems, setOnlyProblems] = useState(false)

  const load = useCallback(() => {
    api.companies().then(setCompanies, (e: Error) => setError(e.message))
  }, [])
  useEffect(load, [load, reloadKey])

  const setActive = async (c: Company, active: boolean) => {
    setCompanies((list) => list?.map((x) => (x.id === c.id ? { ...x, active } : x)) ?? null)
    try {
      await api.updateCompany(c.id, { active })
    } catch (e) {
      setError((e as Error).message)
      load()
    }
  }

  const remove = async (c: Company) => {
    if (!confirm(`Remove ${c.name} and all its stored jobs?`)) return
    try {
      await api.deleteCompany(c.id)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase()
    return (companies ?? []).filter(
      (c) =>
        (!needle || c.name.toLowerCase().includes(needle) || c.ats.includes(needle)) &&
        (!onlyProblems || c.last_error || !c.active),
    )
  }, [companies, filter, onlyProblems])

  const stats = useMemo(() => {
    const list = companies ?? []
    return {
      total: list.length,
      active: list.filter((c) => c.active).length,
      errors: list.filter((c) => c.last_error).length,
      jobs: list.reduce((n, c) => n + (c.active ? c.active_jobs : 0), 0),
    }
  }, [companies])

  return (
    <div className="companies">
      <AddCompanyForm onAdded={load} />

      {error && <div className="alert">{error}</div>}

      <div className="results-header">
        <span>
          <strong>{stats.total}</strong> companies · {stats.active} active · {stats.jobs} matching jobs
          {stats.errors > 0 && <span className="warn"> · {stats.errors} with errors</span>}
        </span>
        <span className="row">
          <label className="checkbox">
            <input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />
            Errors / inactive only
          </label>
          <input type="search" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </span>
      </div>

      <table className="company-table">
        <thead>
          <tr>
            <th>Active</th>
            <th>Company</th>
            <th>Board</th>
            <th className="num">Jobs</th>
            <th>Last scraped</th>
            <th>Last error</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {visible.map((c) => (
            <tr key={c.id} className={c.active ? '' : 'inactive'}>
              <td>
                <label className="switch" title={c.active ? 'Deactivate' : 'Activate'}>
                  <input type="checkbox" checked={c.active} onChange={(e) => setActive(c, e.target.checked)} />
                  <span />
                </label>
              </td>
              <td>
                <a href={`/?company=${c.id}`}>{c.name}</a>
              </td>
              <td>
                <a href={c.careers_url} target="_blank" rel="noopener noreferrer" className="muted">
                  {c.ats_label}
                  {c.ats_slug && ` / ${c.ats_slug}`} ↗
                </a>
              </td>
              <td className="num">{c.active_jobs}</td>
              <td className="muted">{timeAgo(c.last_scraped_at)}</td>
              <td className="error-cell" title={c.last_error}>
                {c.last_error}
              </td>
              <td>
                <button className="link danger" onClick={() => remove(c)}>
                  remove
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {companies && visible.length === 0 && <div className="empty">No companies match.</div>}
    </div>
  )
}

function AddCompanyForm({ onAdded }: { onAdded: () => void }) {
  const [url, setUrl] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!url.trim()) return
    setBusy(true)
    setMessage(null)
    try {
      const c = await api.addCompany(url.trim(), name.trim() || undefined)
      setMessage({
        ok: !c.last_error,
        text: c.last_error
          ? `Added ${c.name} (${c.ats_label}), but the first scrape failed: ${c.last_error}`
          : `Added ${c.name} via ${c.ats_label}${c.ats_slug ? ` (${c.ats_slug})` : ''}: ${c.active_jobs} matching job${c.active_jobs === 1 ? '' : 's'}.`,
      })
      setUrl('')
      setName('')
      onAdded()
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="add-company" onSubmit={submit}>
      <h3>Add a company</h3>
      <p className="muted small">
        Paste a careers page or job board URL. Greenhouse, Lever, Ashby, Personio, SmartRecruiters, Recruitee and
        Workable boards are detected automatically; other pages work if they publish schema.org job data.
      </p>
      <div className="row">
        <input
          type="url"
          required
          placeholder="https://jobs.ashbyhq.com/acme or https://acme.com/careers"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          className="grow"
        />
        <input type="text" placeholder="Name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn primary" disabled={busy}>
          {busy ? 'Detecting…' : 'Add'}
        </button>
      </div>
      {message && <div className={message.ok ? 'notice' : 'alert'}>{message.text}</div>}
    </form>
  )
}
