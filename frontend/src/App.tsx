import { useCallback, useEffect, useState } from 'react'
import { CompaniesPage } from './CompaniesPage'
import { JobsPage } from './JobsPage'
import { ScrapeStatus } from './ScrapeStatus'

type Tab = 'jobs' | 'companies'

function currentTab(): Tab {
  return location.hash === '#companies' ? 'companies' : 'jobs'
}

export default function App() {
  const [tab, setTab] = useState<Tab>(currentTab)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const onHash = () => setTab(currentTab())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const onScrapeFinished = useCallback(() => setReloadKey((k) => k + 1), [])

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <span className="logo">⌘</span> Job Searcher
          <span className="muted small">Berlin · Remote in Germany</span>
        </div>
        <nav>
          <a href="#" className={tab === 'jobs' ? 'active' : ''}>
            Jobs
          </a>
          <a href="#companies" className={tab === 'companies' ? 'active' : ''}>
            Companies
          </a>
        </nav>
        <ScrapeStatus onFinished={onScrapeFinished} />
      </header>
      <div className="container">
        {tab === 'jobs' ? <JobsPage reloadKey={reloadKey} /> : <CompaniesPage reloadKey={reloadKey} />}
      </div>
    </>
  )
}
