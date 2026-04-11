import { useState, useEffect } from 'react'
import { Database, ChevronDown } from 'lucide-react'
import { jobsApi } from '../api/client'
import { DataViewer } from './DataViewer'

export function DataPage() {
  const [jobs, setJobs] = useState([])
  const [selectedJob, setSelectedJob] = useState(null)
  const [mode, setMode] = useState('messages')

  useEffect(() => {
    jobsApi.list().then(({ data }) => {
      setJobs(data)
      if (data.length > 0 && !selectedJob) setSelectedJob(data[0].id)
    })
  }, [])

  const job = jobs.find((j) => j.id === selectedJob)

  return (
    <div style={{ maxWidth: 1200, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.2rem' }}>
            Data Browser
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
            Browse scraped messages and media across all jobs
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ position: 'relative' }}>
            <select
              value={selectedJob || ''}
              onChange={(e) => setSelectedJob(e.target.value)}
              style={{ width: 'auto', paddingRight: '2rem', minWidth: 220, fontSize: '0.875rem' }}
            >
              {jobs.length === 0 && <option value="">No jobs available</option>}
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.channel_title || j.channel_target}
                </option>
              ))}
            </select>
          </div>

          <div style={{
            display: 'flex',
            background: 'var(--bg-elevated)',
            borderRadius: 'var(--radius-sm)',
            padding: 2,
            gap: 2,
          }}>
            {['messages', 'media'].map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                style={{
                  padding: '0.3rem 0.75rem',
                  borderRadius: 4,
                  fontSize: '0.8rem',
                  fontWeight: 500,
                  background: mode === m ? 'var(--bg-card)' : 'transparent',
                  color: mode === m ? 'var(--text-primary)' : 'var(--text-muted)',
                  border: mode === m ? '1px solid var(--border)' : '1px solid transparent',
                  cursor: 'pointer',
                  textTransform: 'capitalize',
                  transition: 'all 0.12s',
                }}
              >
                {m}
              </button>
            ))}
          </div>
        </div>
      </div>

      {!selectedJob ? (
        <div style={{
          padding: '4rem 2rem', textAlign: 'center',
          border: '1px dashed var(--border)', borderRadius: 'var(--radius-lg)',
          display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '1rem',
          color: 'var(--text-muted)',
        }}>
          <Database size={32} style={{ opacity: 0.4 }} />
          <div>
            <div style={{ fontWeight: 600, marginBottom: '0.35rem', color: 'var(--text-secondary)' }}>No data yet</div>
            <div style={{ fontSize: '0.875rem' }}>Create a scraping job first</div>
          </div>
        </div>
      ) : (
        <DataViewer
          jobId={selectedJob}
          mode={mode}
          isForum={job?.is_forum}
        />
      )}
    </div>
  )
}
