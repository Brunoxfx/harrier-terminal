import { useState } from 'react'
import { motion } from 'framer-motion'
import { Plus, Activity, MessageSquare, Image, TrendingUp, Zap } from 'lucide-react'
import { JobCard } from './JobCard'
import { NewJobModal } from './NewJobModal'
import { ChannelList } from './ChannelList'
import { useJobs } from '../hooks/useJobs'

const statusOrder = ['running', 'paused', 'pending', 'completed', 'stopped', 'failed']

export function Dashboard({ wsEvents, onJobCreated }) {
  const { jobs, loading, refresh } = useJobs(wsEvents)
  const [showModal, setShowModal] = useState(false)
  const [prefill, setPrefill] = useState({})

  const totalMessages = jobs.reduce((a, j) => a + (j.progress_messages || 0), 0)
  const totalMedia = jobs.reduce((a, j) => a + (j.progress_media || 0), 0)
  const activeJobs = jobs.filter((j) => ['running', 'paused'].includes(j.status)).length
  const sorted = [...jobs].sort((a, b) => statusOrder.indexOf(a.status) - statusOrder.indexOf(b.status))

  const handleStartFromChannel = (channel, phone) => {
    setPrefill({
      channel: channel.username ? `@${channel.username}` : `-100${channel.id}`,
      phone,
    })
    setShowModal(true)
  }

  return (
    <div style={{ maxWidth: 1200, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.25rem' }}>
            Dashboard
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
            Monitor and control your scraping operations
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => { setPrefill({}); setShowModal(true) }}>
          <Plus size={16} /> New Job
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '1rem' }}>
        {[
          { icon: <Activity size={18} />, label: 'Active Jobs', value: activeJobs, color: 'var(--success)', accent: 'var(--success-muted)' },
          { icon: <MessageSquare size={18} />, label: 'Total Messages', value: totalMessages.toLocaleString(), color: 'var(--text-accent)', accent: 'var(--accent-muted)' },
          { icon: <Image size={18} />, label: 'Total Media', value: totalMedia.toLocaleString(), color: 'var(--cyan)', accent: 'var(--cyan-muted)' },
          { icon: <TrendingUp size={18} />, label: 'Total Jobs', value: jobs.length, color: 'var(--warning)', accent: 'var(--warning-muted)' },
        ].map(({ icon, label, value, color, accent }) => (
          <motion.div
            key={label}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className="card"
            style={{ padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '0.85rem' }}
          >
            <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-sm)', background: accent, display: 'flex', alignItems: 'center', justifyContent: 'center', color }}>
              {icon}
            </div>
            <div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 500, marginBottom: '0.25rem' }}>{label}</div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700, letterSpacing: '-0.03em' }}>{value}</div>
            </div>
          </motion.div>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '2rem', alignItems: 'start' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <h2 style={{ fontWeight: 600, fontSize: '0.95rem', color: 'var(--text-secondary)' }}>Active Jobs</h2>
          {loading ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {[...Array(2)].map((_, i) => <div key={i} className="skeleton" style={{ height: 160, borderRadius: 'var(--radius-lg)' }} />)}
            </div>
          ) : sorted.length === 0 ? (
            <div style={{
              padding: '3rem 2rem', textAlign: 'center',
              border: '1px dashed var(--border)', borderRadius: 'var(--radius-lg)',
              display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '1rem',
            }}>
              <div style={{ width: 44, height: 44, background: 'var(--bg-elevated)', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
                <Zap size={20} />
              </div>
              <div>
                <div style={{ fontWeight: 600, marginBottom: '0.25rem' }}>No jobs yet</div>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>Pick a channel on the right to get started</div>
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {sorted.map((job) => <JobCard key={job.id} job={job} onAction={refresh} />)}
            </div>
          )}
        </div>

        <ChannelList onStartJob={handleStartFromChannel} />
      </div>

      <NewJobModal
        open={showModal}
        prefill={prefill}
        onClose={() => setShowModal(false)}
        onCreated={(id) => { refresh(); onJobCreated?.(id) }}
      />
    </div>
  )
}
