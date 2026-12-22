
import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'

const API = (
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

const ECOMMERCE_SITES = [
  {
    id: 'ecommerce_test_a',
    name: 'QA Automation Labs Demo Store',
    description: 'Authorized demo store · Read-only browser inspection',
  },
  {
    id: 'ecommerce_test_b',
    name: 'SauceDemo',
    description: 'Public demo storefront · Read-only browser inspection',
  },
]

const HONEYPOT_PLATFORMS = [
  { id: 'test_messenger', name: 'Test Messenger' },
  { id: 'test_instagram', name: 'Test Instagram' },
  { id: 'test_whatsapp', name: 'Test WhatsApp' },
  { id: 'test_telegram', name: 'Test Telegram' },
  { id: 'test_x', name: 'Test X' },
  { id: 'test_ecommerce', name: 'Test E-commerce' },
]

async function request(path, options = {}) {
  let response

  try {
    response = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        ...(options.body !== undefined
          ? { 'Content-Type': 'application/json' }
          : {}),
        ...(options.headers || {}),
      },
    })
  } catch {
    throw new Error(
      `Cannot connect to backend at ${API}. Check the backend server and network connection.`
    )
  }

  const text = await response.text()
  let data = null

  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { detail: text }
  }

  if (!response.ok) {
    const detail = data?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : data?.message || `HTTP ${response.status}`

    throw new Error(`${message} (HTTP ${response.status})`)
  }

  return data
}

function pretty(value) {
  if (value === null || value === undefined) return '—'

  if (typeof value === 'string') {
    try {
      return JSON.stringify(JSON.parse(value), null, 2)
    } catch {
      return value
    }
  }

  return JSON.stringify(value, null, 2)
}

function getId(item) {
  return item?.id ?? item?.investigation_id ?? item?.investigationId
}

function getEvidenceId(item) {
  return item?.evidence_id ?? item?.id
}

function getRows(data, collectionName) {
  if (Array.isArray(data)) return data
  if (Array.isArray(data?.[collectionName])) return data[collectionName]
  if (Array.isArray(data?.items)) return data.items
  return []
}

function parseAnalysis(item) {
  let raw = item?.analysis_result ?? item?.result ?? item

  for (let attempt = 0; attempt < 4 && typeof raw === 'string'; attempt++) {
    try {
      raw = JSON.parse(raw)
    } catch {
      return { raw_result: raw }
    }
  }

  return raw && typeof raw === 'object' ? raw : {}
}

function collectIndicators(value, path = '', output = []) {
  if (!value || typeof value !== 'object') return output

  const keys = new Set([
    'emails',
    'email_addresses',
    'urls',
    'links',
    'ip_addresses',
    'ips',
    'domains',
    'phone_numbers',
    'phone_numbers_found',
  ])

  for (const [key, item] of Object.entries(value)) {
    const currentPath = path ? `${path}.${key}` : key

    if (keys.has(key.toLowerCase()) && Array.isArray(item)) {
      item.forEach((indicator) => {
        if (indicator === null || indicator === undefined) return

        const text = String(indicator).trim()

        if (text) {
          output.push({
            type: key.toLowerCase(),
            value: text,
            source: currentPath,
          })
        }
      })
    } else if (item && typeof item === 'object') {
      collectIndicators(item, currentPath, output)
    }
  }

  return output
}

function makeTestId(prefix) {
  if (globalThis.crypto?.randomUUID) {
    return `${prefix}-${globalThis.crypto.randomUUID()}`
  }

  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 100000)}`
}

function StatCard({ label, value }) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  )
}

function Section({ title, children, action }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function ResultPanel({ title, data, filename }) {
  if (!data) return null

  const content = pretty(data)

  function downloadJSON() {
    const blob = new Blob([content], {
      type: 'application/json;charset=utf-8',
    })

    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')

    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="result-panel">
      <details className="details" open>
        <summary>{title}</summary>
        <pre>{content}</pre>

        <button
          type="button"
          className="button secondary"
          onClick={downloadJSON}
        >
          Download JSON
        </button>
      </details>
    </div>
  )
}

function App() {
  const [investigations, setInvestigations] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [evidence, setEvidence] = useState([])
  const [analyses, setAnalyses] = useState([])
  const [connectorStatus, setConnectorStatus] = useState(null)

  const [backendStatus, setBackendStatus] = useState('checking')
  const [lastHealthCheck, setLastHealthCheck] = useState(null)

  const [newTitle, setNewTitle] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [evidenceTitle, setEvidenceTitle] = useState('')
  const [evidenceContent, setEvidenceContent] = useState('')
  const [evidenceSourceUrl, setEvidenceSourceUrl] = useState('')

  const [ecommerceResults, setEcommerceResults] = useState({})
  const [catalogResults, setCatalogResults] = useState({})
  const [correlationResult, setCorrelationResult] = useState(null)
  const [reportResult, setReportResult] = useState(null)

  const [hpPlatform, setHpPlatform] = useState('test_messenger')
  const [hpAccountId, setHpAccountId] = useState(
    'authorized-test-account-01'
  )
  const [hpConversationId, setHpConversationId] = useState(() =>
    makeTestId('test-conversation')
  )
  const [hpMessageId, setHpMessageId] = useState(() =>
    makeTestId('test-message')
  )
  const [hpMessageText, setHpMessageText] = useState(
    'Authorized honeypot integration test. Contact test@example.com. Test URL https://example.com/test'
  )
  const [hpSourceUrl, setHpSourceUrl] = useState('')
  const [hpAuthorized, setHpAuthorized] = useState(false)
  const [hpConsent, setHpConsent] = useState(false)
  const [hpSubmitting, setHpSubmitting] = useState(false)
  const [hpResult, setHpResult] = useState(null)
  const [hpError, setHpError] = useState('')

  const [loading, setLoading] = useState(false)
  const [actionLoading, setActionLoading] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const selectedInvestigation = useMemo(
    () =>
      investigations.find(
        (item) => String(getId(item)) === String(selectedId)
      ),
    [investigations, selectedId]
  )

  const indicators = useMemo(() => {
    const unique = new Map()

    analyses.forEach((analysis) => {
      const type = String(analysis.analysis_type || '').toLowerCase()

      if (!type.includes('extraction') && !type.includes('indicator')) {
        return
      }

      const parsed = parseAnalysis(analysis)

      collectIndicators(parsed).forEach((indicator) => {
        const row = {
          ...indicator,
          evidenceId: analysis.evidence_id ?? analysis.evidenceId,
          analysisId: analysis.id,
          verificationStatus:
            parsed.verification_status ||
            parsed.extracted_data?.verification_status ||
            'unverified',
          simulationOnly:
            parsed.simulation_only === true ||
            parsed.extracted_data?.simulation_only === true,
        }

        const key = [
          row.evidenceId,
          row.type,
          row.value.toLowerCase(),
        ].join(':')

        if (!unique.has(key)) unique.set(key, row)
      })
    })

    return Array.from(unique.values())
  }, [analyses])

  const checkBackendHealth = useCallback(async () => {
    try {
      await request('/health')
      setBackendStatus('online')
      setLastHealthCheck(new Date().toLocaleTimeString())
    } catch {
      setBackendStatus('offline')
      setLastHealthCheck(new Date().toLocaleTimeString())
    }
  }, [])

  useEffect(() => {
    checkBackendHealth()

    const timer = window.setInterval(checkBackendHealth, 5000)

    return () => window.clearInterval(timer)
  }, [checkBackendHealth])

  const loadInvestigations = useCallback(async () => {
    setLoading(true)

    try {
      const data = await request('/investigations/')
      const rows = getRows(data, 'investigations')

      setInvestigations(rows)

      setSelectedId((current) => {
        if (!rows.length) return ''

        const exists = rows.some(
          (item) => String(getId(item)) === String(current)
        )

        return exists ? current : String(getId(rows[0]))
      })

      return rows
    } catch (err) {
      setError(`Could not load investigations: ${err.message}`)
      throw err
    } finally {
      setLoading(false)
    }
  }, [])

  const loadConnectorStatus = useCallback(async () => {
    try {
      setConnectorStatus(await request('/connectors/status'))
    } catch (err) {
      setConnectorStatus({
        status: 'error',
        message: err.message,
      })
    }
  }, [])

  const loadEvidenceAndAnalyses = useCallback(async (investigationId) => {
    if (!investigationId) {
      setEvidence([])
      setAnalyses([])
      return
    }

    try {
      const data = await request(
        `/investigations/${encodeURIComponent(investigationId)}/evidence/`
      )

      const rows = getRows(data, 'evidence')

      setEvidence(rows)

      const groups = await Promise.all(
        rows.map(async (item) => {
          const evidenceId = getEvidenceId(item)

          if (evidenceId == null) return []

          try {
            const result = await request(
              `/evidence/${encodeURIComponent(evidenceId)}/analysis/`
            )

            return getRows(result, 'analyses').map((analysis) => ({
              ...analysis,
              evidence_id: analysis.evidence_id ?? evidenceId,
            }))
          } catch (err) {
            console.error(
              `Analysis loading failed for evidence ${evidenceId}:`,
              err.message
            )

            return []
          }
        })
      )

      setAnalyses(groups.flat())
    } catch (err) {
      setEvidence([])
      setAnalyses([])

      throw new Error(`Could not load evidence: ${err.message}`)
    }
  }, [])

  const refreshAll = useCallback(async () => {
    setError('')
    setNotice('')

    await Promise.all([
      checkBackendHealth(),
      loadInvestigations(),
      loadConnectorStatus(),
    ])

    if (selectedId) {
      try {
        await loadEvidenceAndAnalyses(selectedId)
      } catch (err) {
        setError(err.message)
      }
    }
  }, [
    checkBackendHealth,
    loadInvestigations,
    loadConnectorStatus,
    loadEvidenceAndAnalyses,
    selectedId,
  ])

  useEffect(() => {
    loadInvestigations()
    loadConnectorStatus()
  }, [loadInvestigations, loadConnectorStatus])

  useEffect(() => {
    let cancelled = false

    async function loadSelectedInvestigation() {
      setCorrelationResult(null)
      setReportResult(null)
      setError('')

      if (!selectedId) {
        setEvidence([])
        setAnalyses([])
        return
      }

      try {
        await loadEvidenceAndAnalyses(selectedId)
      } catch (err) {
        if (!cancelled) setError(err.message)
      }
    }

    loadSelectedInvestigation()

    return () => {
      cancelled = true
    }
  }, [selectedId, loadEvidenceAndAnalyses])

  async function handleCreateInvestigation(event) {
    event.preventDefault()
    setError('')
    setNotice('')

    if (!newTitle.trim()) {
      setError('Enter an investigation title.')
      return
    }

    setActionLoading('create')

    try {
      const created = await request('/investigations/', {
        method: 'POST',
        body: JSON.stringify({
          title: newTitle.trim(),
          description: newDescription.trim(),
        }),
      })

      setNewTitle('')
      setNewDescription('')

      await loadInvestigations()

      const createdId = getId(created)

      if (createdId != null) setSelectedId(String(createdId))

      setNotice(`Investigation created successfully. ID: ${createdId}`)
    } catch (err) {
      setError(`Could not create investigation: ${err.message}`)
    } finally {
      setActionLoading('')
    }
  }

  async function extractAndSaveAnalysis(evidenceId) {
    const result = await request(
      `/evidence/${encodeURIComponent(evidenceId)}/extract`,
      {
        method: 'POST',
        body: JSON.stringify({}),
      }
    )

    const extraction = result?.extraction ?? result?.result ?? result

    await request(
      `/evidence/${encodeURIComponent(evidenceId)}/analysis/`,
      {
        method: 'POST',
        body: JSON.stringify({
          evidence_id: Number(evidenceId),
          analysis_type: 'automatic_message_extraction',
          analysis_result: JSON.stringify(extraction),
        }),
      }
    )

    return extraction
  }

  async function handleAddEvidence(event) {
    event.preventDefault()
    setError('')
    setNotice('')

    if (!selectedId) {
      setError('Select an investigation first.')
      return
    }

    if (!evidenceTitle.trim() || !evidenceContent.trim()) {
      setError('Enter both the evidence title and content.')
      return
    }

    const investigationId = Number(selectedId)

    if (!Number.isInteger(investigationId)) {
      setError('Invalid investigation ID.')
      return
    }

    setActionLoading('evidence')

    try {
      const created = await request(
        `/investigations/${investigationId}/evidence/`,
        {
          method: 'POST',
          body: JSON.stringify({
            investigation_id: investigationId,
            source_name: evidenceTitle.trim(),
            source_url: evidenceSourceUrl.trim(),
            evidence_type: 'text',
            raw_content: evidenceContent.trim(),
          }),
        }
      )

      const evidenceId = getEvidenceId(created)

      setEvidenceTitle('')
      setEvidenceContent('')
      setEvidenceSourceUrl('')

      await loadEvidenceAndAnalyses(investigationId)

      if (evidenceId == null) {
        setNotice(
          'Evidence request completed. Refresh to verify the saved record.'
        )
        return
      }

      try {
        await extractAndSaveAnalysis(evidenceId)
        await loadEvidenceAndAnalyses(investigationId)

        setNotice(`Evidence saved and extracted. Evidence ID: ${evidenceId}`)
      } catch (err) {
        setNotice(
          `Evidence ${evidenceId} was saved, but extraction failed: ${err.message}`
        )
      }
    } catch (err) {
      setError(`Could not add evidence: ${err.message}`)
    } finally {
      setActionLoading('')
    }
  }

  async function handleExtract(evidenceId) {
    if (evidenceId == null) {
      setError('Evidence ID is missing.')
      return
    }

    setError('')
    setNotice('')
    setActionLoading(`extract-${evidenceId}`)

    try {
      await extractAndSaveAnalysis(evidenceId)
      await loadEvidenceAndAnalyses(selectedId)

      setNotice(`Extraction completed for evidence ${evidenceId}.`)
    } catch (err) {
      setError(`Extraction failed: ${err.message}`)
    } finally {
      setActionLoading('')
    }
  }

  async function handleHoneypotSubmit(event) {
    event.preventDefault()
    setHpError('')
    setHpResult(null)

    if (!selectedId) {
      setHpError('Select an investigation first.')
      return
    }

    if (
      !hpAccountId.trim() ||
      !hpConversationId.trim() ||
      !hpMessageId.trim()
    ) {
      setHpError('Account ID, conversation ID and message ID are required.')
      return
    }

    if (!hpMessageText.trim()) {
      setHpError('Enter a synthetic test message.')
      return
    }

    if (!hpAuthorized || !hpConsent) {
      setHpError('Confirm both authorization and participant consent.')
      return
    }

    if (
      selectedInvestigation?.status &&
      String(selectedInvestigation.status).toLowerCase() !== 'open'
    ) {
      setHpError(
        `Investigation ${selectedId} is not open. Select an open investigation.`
      )
      return
    }

    const payload = {
      investigation_id: Number(selectedId),
      platform: hpPlatform,
      account_id: hpAccountId.trim(),
      conversation_id: hpConversationId.trim(),
      message_id: hpMessageId.trim(),
      message_text: hpMessageText.trim(),
      received_at: null,
      source_url: hpSourceUrl.trim() || null,
      authorized_test_event: true,
      participant_consent_confirmed: true,
    }

    setHpSubmitting(true)

    try {
      const data = await request('/connectors/test/inbound-message', {
        method: 'POST',
        body: JSON.stringify(payload),
      })

      setHpResult(data)

      if (
        data?.status === 'captured' ||
        data?.status === 'already_captured'
      ) {
        await loadEvidenceAndAnalyses(selectedId)

        setNotice(
          data.status === 'captured'
            ? `Honeypot test event captured. Evidence ID: ${data.evidence_id ?? 'returned by backend'}.`
            : 'This test event was already captured. Existing evidence has been refreshed.'
        )
      }
    } catch (err) {
      setHpError(`Honeypot test failed: ${err.message}`)
    } finally {
      setHpSubmitting(false)
    }
  }

  function resetHoneypotIds() {
    setHpConversationId(makeTestId('test-conversation'))
    setHpMessageId(makeTestId('test-message'))
    setHpResult(null)
    setHpError('')
  }

  async function handleInvestigationAction(action) {
    if (!selectedId) {
      setError('Select an investigation first.')
      return
    }

    if (!evidence.length) {
      setError(
        `Investigation ${selectedId} has no evidence. Add evidence first, then run ${action === 'correlate' ? 'correlation' : 'report generation'}.`
      )
      return
    }

    setError('')
    setNotice('')
    setActionLoading(action)

    if (action === 'correlate') setCorrelationResult(null)
    if (action === 'report') setReportResult(null)

    try {
      const data = await request(
        `/investigations/${encodeURIComponent(selectedId)}/${action}`,
        {
          method: 'POST',
          body: JSON.stringify({}),
        }
      )

      if (action === 'correlate') {
        setCorrelationResult(data)

        setNotice(
          `Correlation completed. Evidence: ${data?.evidence_count ?? evidence.length}; correlations: ${data?.correlation_count ?? data?.correlations?.length ?? 0}.`
        )
      } else {
        setReportResult(data)
        setNotice('Report generated successfully.')
      }

      await loadEvidenceAndAnalyses(selectedId)
    } catch (err) {
      setError(
        `${action === 'correlate' ? 'Correlation' : 'Report generation'} failed for investigation ${selectedId}: ${err.message}`
      )
    } finally {
      setActionLoading('')
    }
  }

  async function handleEcommerceCheck(siteId) {
    setError('')
    setNotice('')
    setActionLoading(`check-${siteId}`)

    try {
      const data = await request(
        `/connectors/ecommerce/${encodeURIComponent(siteId)}/check`,
        {
          method: 'POST',
          body: JSON.stringify({}),
        }
      )

      setEcommerceResults((current) => ({
        ...current,
        [siteId]: data,
      }))

      setNotice('E-commerce connector check completed.')

      await loadConnectorStatus()
    } catch (err) {
      setEcommerceResults((current) => ({
        ...current,
        [siteId]: { error: err.message },
      }))

      setError(`Connector check failed: ${err.message}`)
    } finally {
      setActionLoading('')
    }
  }

  async function handleCatalog(siteId) {
    setError('')
    setNotice('')
    setActionLoading(`catalog-${siteId}`)

    try {
      const data = await request(
        `/connectors/ecommerce/${encodeURIComponent(siteId)}/catalog`,
        {
          method: 'POST',
          body: JSON.stringify({}),
        }
      )

      setCatalogResults((current) => ({
        ...current,
        [siteId]: data,
      }))

      setNotice('Catalog inspection completed.')
    } catch (err) {
      setCatalogResults((current) => ({
        ...current,
        [siteId]: { error: err.message },
      }))

      setError(`Catalog inspection failed: ${err.message}`)
    } finally {
      setActionLoading('')
    }
  }

  const evidenceCount = evidence.length
  const analysisCount = analyses.length
  const indicatorCount = indicators.length

  return (
    <main className="app">
      <style>{`
        .animated-brand-title {
          display: grid;
          position: relative;
          min-height: 1.6em;
          margin: 0;
          color: #ff3030;
          line-height: 1.35;
        }

        .animated-brand-title .brand-word {
          grid-area: 1 / 1;
          align-self: center;
          visibility: hidden;
          opacity: 0;
          animation: cyberWordSwap 4s steps(1, end) infinite;
        }

        .animated-brand-title .brand-main {
          animation-delay: 0s;
        }

        .animated-brand-title .brand-tamil {
          animation-delay: 2s;
        }

        @keyframes cyberWordSwap {
          0%, 49.999% {
            visibility: visible;
            opacity: 1;
          }

          50%, 100% {
            visibility: hidden;
            opacity: 0;
          }
        }

        .cyber-tagline {
          margin-top: 8px;
          color: #a7ffb5;
          font-weight: 600;
          letter-spacing: 1px;
          animation: none;
        }

        @media (prefers-reduced-motion: reduce) {
          .animated-brand-title .brand-word {
            animation: none;
          }

          .animated-brand-title .brand-main {
            visibility: visible;
            opacity: 1;
          }
        }
      `}</style>

      <header className="topbar">
        <div className="brand-block">
          <p className="eyebrow">OSINT MULTI-AGENT PLATFORM</p>

          <h1 className="animated-brand-title">
            <span className="brand-word brand-main">
              AGENT KANNAYIRAM
            </span>

            <span className="brand-word brand-tamil" lang="ta">
              ஏஜென்ட் கண்ணாயிரம்
            </span>
          </h1>

          <p className="subtitle cyber-tagline">
            உங்கள் சைபர் நண்பன் · UNGAL CYBER NANBAN
          </p>

          <p className="subtitle">
            Investigation workspace · Evidence analysis · Connector monitoring
          </p>
        </div>

        <div className="header-actions">
          <span
            className={`status-pill backend-pill ${backendStatus}`}
            role="status"
            aria-live="polite"
            title={`Backend: ${API}`}
          >
            <span className="status-dot" />
            {backendStatus === 'online'
              ? 'ONLINE'
              : backendStatus === 'offline'
                ? 'OFFLINE'
                : 'CHECKING'}
          </span>

          <button
            type="button"
            className="button secondary"
            onClick={refreshAll}
            disabled={loading}
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </header>

      <div className="backend-info">
        <span>Backend health endpoint</span>
        <code>{API}/health</code>

        {lastHealthCheck && (
          <span className="last-check">
            Last check: {lastHealthCheck}
          </span>
        )}
      </div>

      {backendStatus === 'offline' && (
        <div className="message error" role="alert">
          Backend is not responding. Check that FastAPI is running and that
          the configured API URL is correct.
        </div>
      )}

      {error && (
        <div className="message error" role="alert">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError('')}
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      {notice && (
        <div className="message success" role="status">
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice('')}
            aria-label="Dismiss notice"
          >
            ×
          </button>
        </div>
      )}

      <section className="stats-grid">
        <StatCard label="Investigations" value={investigations.length} />
        <StatCard label="Evidence records" value={evidenceCount} />
        <StatCard label="Analysis records" value={analysisCount} />
        <StatCard label="Extracted indicators" value={indicatorCount} />
      </section>

      <div className="main-grid">
        <div className="left-column">
          <Section title="Create Investigation">
            <form onSubmit={handleCreateInvestigation} className="form">
              <label htmlFor="investigation-title">Title</label>
              <input
                id="investigation-title"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Enter investigation title"
                required
              />

              <label htmlFor="investigation-description">
                Description
              </label>
              <textarea
                id="investigation-description"
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
                placeholder="Describe the investigation"
                rows={3}
              />

              <button
                className="button primary"
                type="submit"
                disabled={actionLoading === 'create'}
              >
                {actionLoading === 'create'
                  ? 'Creating…'
                  : 'Create Investigation'}
              </button>
            </form>
          </Section>

          <Section title="Investigations">
            {investigations.length === 0 ? (
              <p className="empty">
                No investigations found. Create one to get started.
              </p>
            ) : (
              <div className="investigation-list">
                {investigations.map((item) => {
                  const id = getId(item)
                  const active = String(id) === String(selectedId)

                  return (
                    <button
                      type="button"
                      key={id}
                      className={`investigation-item ${active ? 'active' : ''}`}
                      aria-pressed={active}
                      onClick={() => {
                        setSelectedId(String(id))
                        setCorrelationResult(null)
                        setReportResult(null)
                        setError('')
                        setNotice(
                          `Selected investigation ${id}. Loading its evidence…`
                        )
                      }}
                    >
                      <span className="investigation-name">
                        {item.title || item.name || `Investigation ${id}`}
                      </span>

                      <span className="investigation-meta">
                        ID: {id}
                      </span>

                      {item.status && (
                        <span className="status-pill">
                          {item.status}
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            )}
          </Section>

          <Section title="Add Evidence">
            <p className="muted">
              Selected investigation:{' '}
              <strong>
                {selectedInvestigation?.title ||
                  selectedInvestigation?.name ||
                  selectedId ||
                  'None'}
              </strong>
            </p>

            <form onSubmit={handleAddEvidence} className="form">
              <label htmlFor="evidence-title">
                Evidence title / source name
              </label>
              <input
                id="evidence-title"
                value={evidenceTitle}
                onChange={(e) => setEvidenceTitle(e.target.value)}
                placeholder="Example: Authorized Test Message"
                required
              />

              <label htmlFor="evidence-source-url">
                Source URL (optional)
              </label>
              <input
                id="evidence-source-url"
                type="url"
                value={evidenceSourceUrl}
                onChange={(e) => setEvidenceSourceUrl(e.target.value)}
                placeholder="https://example.com"
              />

              <label htmlFor="evidence-content">Evidence content</label>
              <textarea
                id="evidence-content"
                value={evidenceContent}
                onChange={(e) => setEvidenceContent(e.target.value)}
                placeholder="Paste authorized test evidence here"
                rows={5}
                required
              />

              <button
                className="button primary"
                type="submit"
                disabled={!selectedId || actionLoading === 'evidence'}
              >
                {actionLoading === 'evidence'
                  ? 'Saving and extracting…'
                  : 'Add Evidence'}
              </button>
            </form>
          </Section>

          <div className="honeypot-console">
            <Section
              title="Honeypot Test Console"
              action={
                <span className="simulation-badge">
                  <span className="simulation-dot" />
                  SIMULATION ONLY
                </span>
              }
            >
              <p className="muted honeypot-description">
                Submit a synthetic message to the existing authorized-test
                endpoint. This does not connect to live social-media accounts.
              </p>

              <div className="honeypot-info">
                <div className="honeypot-info-row">
                  <span className="honeypot-info-label">
                    Selected investigation
                  </span>
                  <strong>{selectedId || 'None'}</strong>
                </div>

                <div className="honeypot-info-row">
                  <span className="honeypot-info-label">
                    Backend endpoint
                  </span>
                  <code>POST /connectors/test/inbound-message</code>
                </div>
              </div>

              <form
                onSubmit={handleHoneypotSubmit}
                className="form honeypot-form"
              >
                <div className="honeypot-field">
                  <label htmlFor="hp-platform">Test platform</label>
                  <select
                    id="hp-platform"
                    value={hpPlatform}
                    onChange={(e) => setHpPlatform(e.target.value)}
                    disabled={hpSubmitting}
                  >
                    {HONEYPOT_PLATFORMS.map((platform) => (
                      <option key={platform.id} value={platform.id}>
                        {platform.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="honeypot-field">
                  <label htmlFor="hp-account">Test account ID</label>
                  <input
                    id="hp-account"
                    value={hpAccountId}
                    onChange={(e) => setHpAccountId(e.target.value)}
                    maxLength={200}
                    required
                    disabled={hpSubmitting}
                  />
                </div>

                <div className="honeypot-field">
                  <label htmlFor="hp-conversation">Conversation ID</label>
                  <input
                    id="hp-conversation"
                    value={hpConversationId}
                    onChange={(e) => setHpConversationId(e.target.value)}
                    maxLength={200}
                    required
                    disabled={hpSubmitting}
                  />
                </div>

                <div className="honeypot-field">
                  <label htmlFor="hp-message-id">Message ID</label>
                  <input
                    id="hp-message-id"
                    value={hpMessageId}
                    onChange={(e) => setHpMessageId(e.target.value)}
                    maxLength={200}
                    required
                    disabled={hpSubmitting}
                  />
                </div>

                <div className="honeypot-field">
                  <label htmlFor="hp-message-text">
                    Synthetic test message
                  </label>
                  <textarea
                    id="hp-message-text"
                    value={hpMessageText}
                    onChange={(e) => setHpMessageText(e.target.value)}
                    rows={4}
                    maxLength={10000}
                    required
                    disabled={hpSubmitting}
                  />
                </div>

                <div className="honeypot-field">
                  <label htmlFor="hp-source-url">
                    Test source URL{' '}
                    <span className="optional-label">(optional)</span>
                  </label>
                  <input
                    id="hp-source-url"
                    type="url"
                    value={hpSourceUrl}
                    onChange={(e) => setHpSourceUrl(e.target.value)}
                    placeholder="https://example.com/test"
                    maxLength={2000}
                    disabled={hpSubmitting}
                  />
                </div>

                <div className="honeypot-consents">
                  <label className="honeypot-consent">
                    <input
                      type="checkbox"
                      checked={hpAuthorized}
                      onChange={(e) => setHpAuthorized(e.target.checked)}
                      disabled={hpSubmitting}
                    />
                    <span className="honeypot-consent-text">
                      <strong>Authorization confirmation</strong>
                      <span>
                        I confirm that I am authorized to run this controlled
                        test.
                      </span>
                    </span>
                  </label>

                  <label className="honeypot-consent">
                    <input
                      type="checkbox"
                      checked={hpConsent}
                      onChange={(e) => setHpConsent(e.target.checked)}
                      disabled={hpSubmitting}
                    />
                    <span className="honeypot-consent-text">
                      <strong>Participant consent</strong>
                      <span>
                        Participant consent is confirmed for this test event.
                      </span>
                    </span>
                  </label>
                </div>

                <div className="action-row honeypot-actions">
                  <button
                    type="submit"
                    className="button primary"
                    disabled={
                      hpSubmitting ||
                      !selectedId ||
                      !hpAuthorized ||
                      !hpConsent
                    }
                  >
                    {hpSubmitting
                      ? 'Submitting test event…'
                      : 'Submit Simulated Message'}
                  </button>

                  <button
                    type="button"
                    className="button secondary"
                    disabled={hpSubmitting}
                    onClick={resetHoneypotIds}
                  >
                    Generate New Test IDs
                  </button>
                </div>
              </form>

              {hpError && (
                <div className="message error" role="alert">
                  <span>{hpError}</span>
                  <button
                    type="button"
                    onClick={() => setHpError('')}
                    aria-label="Dismiss honeypot error"
                  >
                    ×
                  </button>
                </div>
              )}

              {hpResult && (
                <div className="result-panel">
                  <details className="details" open>
                    <summary>Honeypot Test Response</summary>

                    <p>
                      <strong>Status:</strong>{' '}
                      {hpResult.status || 'Response received'}
                    </p>

                    <p>
                      <strong>Simulation only:</strong>{' '}
                      {String(hpResult.simulation_only ?? 'Not provided')}
                    </p>

                    {hpResult.investigation_id != null && (
                      <p>
                        <strong>Investigation ID:</strong>{' '}
                        {hpResult.investigation_id}
                      </p>
                    )}

                    {hpResult.evidence_id != null && (
                      <p>
                        <strong>Evidence ID:</strong> {hpResult.evidence_id}
                      </p>
                    )}

                    {hpResult.extraction_status && (
                      <p>
                        <strong>Extraction status:</strong>{' '}
                        {hpResult.extraction_status}
                      </p>
                    )}

                    {hpResult.sha256_hash && (
                      <p>
                        <strong>SHA-256:</strong>
                        <code className="honeypot-hash">
                          {hpResult.sha256_hash}
                        </code>
                      </p>
                    )}

                    {hpResult.message && <p>{hpResult.message}</p>}
                    <pre>{pretty(hpResult)}</pre>
                  </details>
                </div>
              )}
            </Section>
          </div>
        </div>

        <div className="right-column">
          <Section
            title="Investigation Workspace"
            action={
              <span className="status-pill">
                ID: {selectedId || '—'}
              </span>
            }
          >
            {selectedInvestigation ? (
              <>
                <h3>
                  {selectedInvestigation.title ||
                    selectedInvestigation.name ||
                    `Investigation ${selectedId}`}
                </h3>

                <p className="muted">
                  {selectedInvestigation.description ||
                    'No description provided.'}
                </p>

                <p className="muted">
                  {evidence.length} evidence record(s) loaded for this
                  investigation.
                </p>

                <div className="action-row">
                  <button
                    type="button"
                    className="button primary"
                    onClick={() => handleInvestigationAction('correlate')}
                    disabled={
                      !selectedId ||
                      actionLoading === 'correlate' ||
                      actionLoading === 'report'
                    }
                  >
                    {actionLoading === 'correlate'
                      ? 'Correlating…'
                      : 'Correlate Evidence'}
                  </button>

                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => handleInvestigationAction('report')}
                    disabled={
                      !selectedId ||
                      actionLoading === 'report' ||
                      actionLoading === 'correlate'
                    }
                  >
                    {actionLoading === 'report'
                      ? 'Generating…'
                      : 'Generate Report'}
                  </button>
                </div>

                {evidence.length === 0 && (
                  <p className="empty">
                    This investigation has no evidence yet. Add evidence before
                    running correlation or report generation.
                  </p>
                )}

                <ResultPanel
                  title="Correlation Result"
                  data={correlationResult}
                  filename={`correlation-${selectedId}.json`}
                />

                <ResultPanel
                  title="Generated Investigation Report"
                  data={reportResult?.report ?? reportResult}
                  filename={`investigation-report-${selectedId}.json`}
                />
              </>
            ) : (
              <p className="empty">
                Select an investigation to continue.
              </p>
            )}
          </Section>

          <Section title="Evidence Register">
            {evidence.length === 0 ? (
              <p className="empty">
                No evidence records found for investigation {selectedId || '—'}.
                Add evidence or select another investigation.
              </p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Evidence</th>
                      <th>Source</th>
                      <th>Actions</th>
                    </tr>
                  </thead>

                  <tbody>
                    {evidence.map((item, index) => {
                      const id = getEvidenceId(item)

                      const title =
                        item.source_name ||
                        item.title ||
                        item.filename ||
                        `Evidence ${id}`

                      const content = item.raw_content ?? item.content

                      return (
                        <tr key={id ?? index}>
                          <td>{id ?? '—'}</td>

                          <td>
                            <strong>{title}</strong>

                            {content && (
                              <p className="table-description">
                                {String(content).slice(0, 140)}
                                {String(content).length > 140 ? '…' : ''}
                              </p>
                            )}

                            {(item.sha256_hash || item.sha256) && (
                              <p className="table-description hash">
                                SHA-256: {item.sha256_hash || item.sha256}
                              </p>
                            )}
                          </td>

                          <td>{item.source_url || 'Manual evidence'}</td>

                          <td>
                            <button
                              type="button"
                              className="button small secondary"
                              onClick={() => handleExtract(id)}
                              disabled={
                                id == null ||
                                actionLoading === `extract-${id}`
                              }
                            >
                              {actionLoading === `extract-${id}`
                                ? 'Extracting…'
                                : 'Extract'}
                            </button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          <Section title="Extracted Indicators">
            <p className="muted">
              Indicators are pattern-based results. They are not verified
              identities or proof of wrongdoing.
            </p>

            {indicators.length === 0 ? (
              <p className="empty">
                No indicators found. Add evidence containing test values such
                as email addresses, IP addresses or URLs, then run Extract.
              </p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Type</th>
                      <th>Value</th>
                      <th>Evidence</th>
                      <th>Verification</th>
                    </tr>
                  </thead>

                  <tbody>
                    {indicators.map((item, index) => (
                      <tr
                        key={`${item.evidenceId}-${item.type}-${item.value}-${index}`}
                      >
                        <td>
                          <span className="status-pill">{item.type}</span>
                        </td>

                        <td className="indicator-value">{item.value}</td>
                        <td>{item.evidenceId ?? '—'}</td>

                        <td>
                          <span className="status-pill">
                            {item.verificationStatus}
                          </span>

                          {item.simulationOnly && (
                            <span className="simulation-label">
                              Simulation
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {analyses.length > 0 && (
              <details className="details">
                <summary>View raw analysis records</summary>
                <pre>{pretty(analyses)}</pre>
              </details>
            )}
          </Section>
        </div>
      </div>

      <Section title="E-commerce Connectors">
        <p className="muted">
          Use authorized demo stores. These checks are intended for read-only
          inspection and testing.
        </p>

        <div className="connector-grid">
          {ECOMMERCE_SITES.map((site) => (
            <div className="connector-card" key={site.id}>
              <h3>{site.name}</h3>
              <p className="muted">{site.description}</p>

              <div className="action-row">
                <button
                  type="button"
                  className="button primary"
                  onClick={() => handleEcommerceCheck(site.id)}
                  disabled={actionLoading === `check-${site.id}`}
                >
                  {actionLoading === `check-${site.id}`
                    ? 'Checking…'
                    : 'Check Connector'}
                </button>

                <button
                  type="button"
                  className="button secondary"
                  onClick={() => handleCatalog(site.id)}
                  disabled={actionLoading === `catalog-${site.id}`}
                >
                  {actionLoading === `catalog-${site.id}`
                    ? 'Inspecting…'
                    : 'Inspect Catalog'}
                </button>
              </div>

              {ecommerceResults[site.id] && (
                <details className="details" open>
                  <summary>Connector check result</summary>
                  <pre>{pretty(ecommerceResults[site.id])}</pre>
                </details>
              )}

              {catalogResults[site.id] && (
                <details className="details" open>
                  <summary>Catalog result</summary>
                  <pre>{pretty(catalogResults[site.id])}</pre>
                </details>
              )}
            </div>
          ))}
        </div>
      </Section>

      <Section title="Connector Status">
        {connectorStatus ? (
          <pre className="json-view">{pretty(connectorStatus)}</pre>
        ) : (
          <p className="empty">
            Connector status is unavailable. Check the backend connection.
          </p>
        )}
      </Section>

      <footer className="footer">
        AGENT KANNAYIRAM · OSINT Multi-Agent Workspace
      </footer>
    </main>
  )
}

export default App
