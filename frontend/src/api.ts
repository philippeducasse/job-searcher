export type Facet<V = string> = { value: V; label: string; count: number }

export type Job = {
  id: number
  title: string
  company: { id: number; name: string; careers_url: string }
  location_raw: string
  department: string
  is_berlin: boolean
  is_remote_de: boolean
  role_category: string
  role_category_label: string
  seniority: string
  seniority_label: string
  apply_url: string
  posted_at: string | null
  first_seen_at: string
  last_seen_at: string
  is_active: boolean
  applied_at: string | null
  archived_at: string | null
}

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }

export type Facets = {
  total: number
  role_category: Facet[]
  seniority: Facet[]
  location: Facet[]
  applied: Facet[]
  archived: Facet[]
  company: Facet<number>[]
}

export type Company = {
  id: number
  name: string
  ats: string
  ats_label: string
  ats_slug: string
  careers_url: string
  active: boolean
  last_scraped_at: string | null
  last_error: string
  active_jobs: number
  created_at: string
}

export type ScrapeRun = {
  id: number
  started_at: string
  finished_at: string | null
  status: 'running' | 'done' | 'failed'
  companies_total: number
  companies_done: number
  jobs_found: number
  jobs_new: number
  jobs_closed: number
  errors: Record<string, string>
}

export class ApiError extends Error {
  status: number
  body: unknown
  constructor(status: number, body: unknown, message: string) {
    super(message)
    this.status = status
    this.body = body
  }
}

function errorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === 'object') {
    const parts = Object.values(body as Record<string, unknown>).map((v) =>
      Array.isArray(v) ? v.join(' ') : String(v),
    )
    if (parts.length) return parts.join(' ')
  }
  return fallback
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...init?.headers },
  })
  if (res.status === 204) return null as T
  const text = await res.text()
  const body = text ? JSON.parse(text) : null
  if (!res.ok && res.status !== 409) {
    throw new ApiError(res.status, body, errorMessage(body, `${res.status} ${res.statusText}`))
  }
  return body as T
}

export type JobFilters = {
  q: string
  role_category: string[]
  seniority: string[]
  location: string
  company: string[]
  since_days: string
  applied: string
  archived: string
  active: string
  ordering: string
  page: number
}

export const emptyFilters: JobFilters = {
  q: '',
  role_category: [],
  seniority: [],
  location: '',
  company: [],
  since_days: '',
  applied: '',
  archived: '',
  active: 'true',
  ordering: 'newest',
  page: 1,
}

export function filtersToParams(f: JobFilters, { includePage = true } = {}): URLSearchParams {
  const p = new URLSearchParams()
  if (f.q.trim()) p.set('q', f.q.trim())
  f.role_category.forEach((v) => p.append('role_category', v))
  f.seniority.forEach((v) => p.append('seniority', v))
  f.company.forEach((v) => p.append('company', v))
  if (f.location) p.set('location', f.location)
  if (f.since_days) p.set('since_days', f.since_days)
  if (f.applied) p.set('applied', f.applied)
  if (f.archived) p.set('archived', f.archived)
  if (f.active !== 'true') p.set('active', f.active)
  if (f.ordering !== 'newest') p.set('ordering', f.ordering)
  if (includePage && f.page > 1) p.set('page', String(f.page))
  return p
}

export function paramsToFilters(p: URLSearchParams): JobFilters {
  return {
    q: p.get('q') ?? '',
    role_category: p.getAll('role_category'),
    seniority: p.getAll('seniority'),
    company: p.getAll('company'),
    location: p.get('location') ?? '',
    since_days: p.get('since_days') ?? '',
    applied: p.get('applied') ?? '',
    archived: p.get('archived') ?? '',
    active: p.get('active') ?? 'true',
    ordering: p.get('ordering') ?? 'newest',
    page: Number(p.get('page') ?? 1) || 1,
  }
}

export const api = {
  jobs: (f: JobFilters, signal?: AbortSignal) =>
    request<Page<Job>>(`/api/jobs/?${filtersToParams(f)}`, { signal }),
  facets: (f: JobFilters, signal?: AbortSignal) =>
    request<Facets>(`/api/facets/?${filtersToParams(f, { includePage: false })}`, { signal }),
  markApplied: (id: number, applied: boolean) =>
    request<Job>(`/api/jobs/${id}/applied/`, { method: applied ? 'POST' : 'DELETE' }),
  markArchived: (id: number, archived: boolean) =>
    request<Job>(`/api/jobs/${id}/archived/`, { method: archived ? 'POST' : 'DELETE' }),
  companies: () => request<Company[]>('/api/companies/'),
  addCompany: (careers_url: string, name?: string) =>
    request<Company>('/api/companies/', { method: 'POST', body: JSON.stringify({ careers_url, name }) }),
  updateCompany: (id: number, data: Partial<Pick<Company, 'active' | 'name'>>) =>
    request<Company>(`/api/companies/${id}/`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteCompany: (id: number) => request<null>(`/api/companies/${id}/`, { method: 'DELETE' }),
  startScrape: () => request<ScrapeRun>('/api/scrape/', { method: 'POST' }),
  latestScrape: () => request<ScrapeRun | null>('/api/scrape/latest/'),
}
