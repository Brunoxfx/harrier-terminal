import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Send } from 'lucide-react'
import { JobCard } from './JobCard'
import { NewJobModal } from './NewJobModal'
import { useJobs } from '../hooks/useJobs'

const STATUS_FILTERS = ['all', 'running', 'paused', 'completed', 'stopped', 'failed']

export function JobsPage({ wsEvents }) {
  const { jobs, loading, refresh } = useJobs(wsEvents)
  const [showModal, setShowModal] = useState(false)
  const [statusFilter, setStatusFilter] = useState('all')

  const filtered = jobs.filter((j) => statusFilter === 'all' || j.status === statusFilter)

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.2rem' }}>Jobs</h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>{jobs.length} total</p>
        </div>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
          <Link className="btn btn-secondary" to="/album-reposter">
            <Send size={16} /> Repost Albums
          </Link>
          <button className="btn btn-primary" onClick={() => setShowModal(true)}>
            <Plus size={16} /> New Job
          </button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap' }}>
        {STATUS_FILTERS.map((s) => (
          <button
            key={s}
            onClick={() => setStatusFilter(s)}
            style={{
              padding: '0.3rem 0.8rem',
              borderRadius: 99,
              fontSize: '0.78rem',
              fontWeight: 500,
              background: statusFilter === s ? 'var(--bg-elevated)' : 'transparent',
              color: statusFilter === s ? 'var(--text-primary)' : 'var(--text-muted)',
              border: statusFilter === s ? '1px solid var(--border)' : '1px solid transparent',
              cursor: 'pointer',
              textTransform: 'capitalize',
              transition: 'all 0.12s',
            }}
          >
            {s}
            {s !== 'all' && (
              <span style={{ marginLeft: '0.3rem', opacity: 0.6 }}>
                {jobs.filter((j) => j.status === s).length}
              </span>
            )}
          </button>
        ))}
      </div>

      {loading ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {[...Array(4)].map((_, i) => (
            <div key={i} className="skeleton" style={{ height: 160, borderRadius: 'var(--radius-lg)' }} />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div style={{
          padding: '4rem 2rem', textAlign: 'center',
          border: '1px dashed var(--border)', borderRadius: 'var(--radius-lg)',
          color: 'var(--text-muted)', fontSize: '0.875rem',
        }}>
          {statusFilter === 'all' ? 'No jobs yet' : `No ${statusFilter} jobs`}
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))', gap: '1rem' }}>
          {filtered.map((job) => (
            <JobCard key={job.id} job={job} onAction={refresh} />
          ))}
        </div>
      )}

      <NewJobModal
        open={showModal}
        onClose={() => setShowModal(false)}
        onCreated={() => refresh()}
      />
    </div>
  )
}
