import { useState, useEffect } from 'react'

const CATS = {
  product:      { label: 'Product',      color: '#e8a020' },
  core_backend: { label: 'Core Backend', color: '#4e8fd4' },
  infra:        { label: 'Infra',        color: '#8b77f0' },
  tests:        { label: 'Tests',        color: '#2cb8a8' },
  config:       { label: 'Config',       color: '#3d4660' },
}

const FALLBACK_AVATAR = 'data:image/svg+xml,' + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36"><rect width="36" height="36" fill="#0f1120"/><circle cx="18" cy="14" r="6" fill="#272b42"/><ellipse cx="18" cy="28" rx="10" ry="6" fill="#272b42"/></svg>'
)

function fmt(n) {
  return Math.round(n).toLocaleString()
}

function fmtPct(n) {
  return (n * 100).toFixed(0) + '%'
}

function fmtK(n) {
  if (n >= 1000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k'
  return String(n)
}

function ContributorCard({ contributor, index }) {
  const rank = index + 1
  const total = contributor.total_score || 0
  const bd = contributor.breakdown || {}

  const cardDelay = index * 0.06 + 0.04
  const barDelay  = cardDelay + 0.3

  return (
    <div
      className={`card rank-${rank}`}
      style={{ animationDelay: `${cardDelay}s` }}
    >
      <div className="col-rank">
        <div className="rank-num">{String(rank).padStart(2, '0')}</div>
        <img
          className="avatar"
          src={contributor.avatar_url || FALLBACK_AVATAR}
          alt={contributor.login}
          onError={e => { e.currentTarget.src = FALLBACK_AVATAR }}
        />
      </div>

      <div className="col-identity">
        <div className="contributor-login">{contributor.login}</div>
        <div className="score-row">
          <span className="score-val">{fmt(total)}</span>
          <span className="score-unit">pts</span>
        </div>
        <div className="pr-meta">
          {contributor.pr_count} PR{contributor.pr_count !== 1 ? 's' : ''} merged
        </div>
      </div>

      <div className="col-breakdown">
        <div className="breakdown-bar">
          {Object.entries(CATS).map(([key, meta]) => {
            const cat = bd[key]
            if (!cat || cat.score <= 0) return null
            const w = ((cat.score / (total || 1)) * 100).toFixed(3)
            return (
              <div
                key={key}
                className="bar-seg"
                style={{
                  width: `${w}%`,
                  background: meta.color,
                  animationDelay: `${barDelay}s`,
                }}
              />
            )
          })}
        </div>
        <div className="breakdown-pills">
          {Object.entries(CATS).map(([key, meta]) => {
            const cat = bd[key]
            if (!cat || cat.total_loc_added <= 0) return null
            return (
              <div key={key} className="pill">
                <div className="pill-dot" style={{ background: meta.color }} />
                <span>{meta.label}</span>
                <span className="pill-sep">·</span>
                <span className="pill-rate">
                  <span className="pill-rate-label">Code Survivability </span>
                  {fmtPct(cat.survival_rate)}
                  <span className="pill-rate-label"> of {fmtK(cat.total_loc_added)} lines</span>
                </span>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function ErrorState() {
  return (
    <div className="state">
      <div>No data found — copy your generated file into the project:</div>
      <div className="state-cmd">cp data/output.json dashboard/public/output.json</div>
      <div style={{ marginTop: 8, fontSize: 11, color: 'var(--text-dim)' }}>
        Then run <span style={{ color: 'var(--gold)' }}>npm run dev</span> or redeploy to Vercel.
      </div>
    </div>
  )
}

export default function App() {
  const [data, setData]   = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch('/output.json')
      .then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })
      .then(json => {
        if (!json.contributors?.length) throw new Error('empty')
        setData(json)
      })
      .catch(() => setError(true))
  }, [])

  const top5 = data?.contributors?.slice(0, 5) ?? []

  return (
    <div className="page">
      <header>
        <div className="eyebrow">
          <div className="eyebrow-dot" />
          <span className="eyebrow-text">PostHog · Repository Analysis</span>
        </div>
        <h1>
          Engineering<br />
          <em>Impact</em>
        </h1>
        <p className="scoring-desc">
          Contributors are scored by the quality and importance of their code changes over the last 90 days.
          <strong> Code Survivability</strong> measures what percentage of lines added are still present in the codebase today —
          code that gets replaced or reverted scores lower.
          Changes are weighted by <strong> file category</strong>: product-facing code (APIs, frontend) counts for more than
          infrastructure, tests, or config, reflecting direct business impact.
        </p>
        {data && (
          <div className="header-meta">
            <span>{data.window.start} → {data.window.end}</span>
          </div>
        )}
      </header>

      <div id="content">
        {error && <ErrorState />}
        {!error && !data && <div className="state">Loading impact data…</div>}
        {data && (
          <div className="contributors">
            {top5.map((c, i) => (
              <ContributorCard key={c.login} contributor={c} index={i} />
            ))}
          </div>
        )}
      </div>

      <footer>
        <div className="legend">
          {Object.entries(CATS).map(([key, meta]) => (
            <div key={key} className="legend-item">
              <div className="legend-dot" style={{ background: meta.color }} />
              <span>{meta.label}</span>
            </div>
          ))}
        </div>
        <span>score = (surviving_loc² / total_loc) × file_weight</span>
      </footer>
    </div>
  )
}
