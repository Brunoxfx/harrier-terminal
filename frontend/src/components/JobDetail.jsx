import { useState, useEffect, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  ChevronLeft, Play, Pause, Square, RotateCcw, FastForward,
  Download, FileJson, FileSpreadsheet, Archive,
  MessageSquare, Image, Hash, Clock, AlertCircle,
} from 'lucide-react'
import { formatDistanceToNow, format } from 'date-fns'
import { jobsApi, exportApi } from '../api/client'
import { Terminal } from './Terminal'
import { DataViewer } from './DataViewer'
import { useToast } from './Toast'

export function JobDetail({ wsEvents }) {
  const { id } = useParams()
  const [job, setJob] = useState(null)
  const [logs, setLogs] = useState([])
  const [acting, setActing] = useState(false)
  const [tab, setTab] = useState('overview')
  const { toast } = useToast()

  const load = useCallback(async () => {
    try {
      const { data } = await jobsApi.get(id)
      setJob(data)
    } catch (_) {}
  }, [id])

  useEffect(() => {
    load()
    const interval = setInterval(load, 5000)
    return () => clearInterval(interval)
  }, [load])

  useEffect(() => {
    if (!wsEvents) return
    wsEvents.forEach((ev) => {
      if (ev.job_id !== id) return
      if (ev.type === 'job_update') {
        setJob((prev) => prev ? { ...prev, ...ev.data } : prev)
      }
      if (ev.type === 'log') {
        setLogs((prev) => [...prev.slice(-499), {
          level: ev.data.level,
          message: ev.data.message,
          time: format(new Date(), 'HH:mm:ss'),
        }])
      }
    })
  }, [wsEvents, id])

  const act = async (action) => {
    setActing(true)
    try {
      await jobsApi.patch(id, action)
      await load()
    } catch (err) {
      toast('Error', err.response?.data?.detail || 'Action failed', 'error')
    }
    setActing(false)
  }

  if (!job) {
    return (
      <div style={{ padding: '2rem', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
        Loading...
      </div>
    )
  }

  const statusColors = {
    running: 'var(--success)', paused: 'var(--warning)',
    completed: 'var(--cyan)', failed: 'var(--danger)',
    stopped: 'var(--text-muted)', pending: 'var(--text-accent)',
  }

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <Link to="/jobs" className="btn btn-ghost btn-sm"><ChevronLeft size={15} /> Jobs</Link>
        <div style={{ flex: 1 }}>
          <h1 style={{ fontWeight: 700, fontSize: '1.2rem', marginBottom: '0.15rem' }}>
            {job.channel_title || job.channel_target}
          </h1>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{job.channel_target}</div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <span style={{
            display: 'flex', alignItems: 'center', gap: '0.4rem',
            fontSize: '0.8rem', fontWeight: 600,
            color: statusColors[job.status] || 'var(--text-muted)',
          }}>
            <span style={{
              width: 7, height: 7, borderRadius: '50%',
              background: statusColors[job.status],
              animation: job.status === 'running' ? 'pulse-dot 1.5s infinite' : 'none',
            }} />
            {job.status.charAt(0).toUpperCase() + job.status.slice(1)}
          </span>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '1rem' }}>
        {[
          { icon: <MessageSquare size={16} />, label: 'Messages', value: job.progress_messages?.toLocaleString() || '0' },
          { icon: <Image size={16} />, label: 'Media files', value: job.progress_media?.toLocaleString() || '0' },
          { icon: <Hash size={16} />, label: 'Forum topics', value: job.is_forum ? 'Yes' : 'No' },
          { icon: <Clock size={16} />, label: 'Started', value: job.started_at ? formatDistanceToNow(new Date(job.started_at), { addSuffix: true }) : 'Not started' },
        ].map(({ icon, label, value }) => (
          <div key={label} className="card" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: 'var(--text-muted)', fontSize: '0.78rem' }}>
              {icon} {label}
            </div>
            <div style={{ fontWeight: 700, fontSize: '1.25rem' }}>{value}</div>
          </div>
        ))}
      </div>

      {job.error_message && (
        <div style={{
          background: 'var(--danger-muted)', border: '1px solid var(--danger)',
          borderRadius: 'var(--radius)', padding: '1rem',
          display: 'flex', alignItems: 'flex-start', gap: '0.75rem',
          fontSize: '0.875rem', color: 'var(--danger)',
        }}>
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          {job.error_message}
        </div>
      )}

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
        {job.status === 'running' && (
          <button className="btn btn-secondary btn-sm" onClick={() => act('pause')} disabled={acting}>
            <Pause size={13} /> Pause
          </button>
        )}
        {job.status === 'paused' && (
          <button className="btn btn-primary btn-sm" onClick={() => act('resume')} disabled={acting}>
            <Play size={13} /> Resume
          </button>
        )}
        {['running', 'paused', 'waiting'].includes(job.status) && (
          <button className="btn btn-secondary btn-sm" onClick={() => act('stop')} disabled={acting}>
            <Square size={13} /> Stop
          </button>
        )}
        {['completed', 'stopped', 'failed'].includes(job.status) && (
          <button className="btn btn-primary btn-sm" onClick={() => act('continue')} disabled={acting}>
            <FastForward size={13} /> Continue
          </button>
        )}
        {['completed', 'stopped', 'failed'].includes(job.status) && (
          <button className="btn btn-secondary btn-sm" onClick={() => act('restart')} disabled={acting}>
            <RotateCcw size={13} /> Restart
          </button>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: '0.5rem' }}>
          <a href={exportApi.csv(id)} className="btn btn-secondary btn-sm" download>
            <FileSpreadsheet size={13} /> CSV
          </a>
          <a href={exportApi.json(id)} className="btn btn-secondary btn-sm" download>
            <FileJson size={13} /> JSON
          </a>
          <a href={exportApi.zip(id)} className="btn btn-primary btn-sm" download>
            <Archive size={13} /> ZIP
          </a>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '0.25rem', borderBottom: '1px solid var(--border)', paddingBottom: '0' }}>
        {['overview', 'messages', 'media'].map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{
              padding: '0.5rem 1rem',
              fontSize: '0.875rem',
              fontWeight: tab === t ? 600 : 400,
              color: tab === t ? 'var(--text-primary)' : 'var(--text-secondary)',
              background: 'transparent',
              border: 'none',
              borderBottom: tab === t ? '2px solid var(--accent)' : '2px solid transparent',
              cursor: 'pointer',
              marginBottom: '-1px',
              textTransform: 'capitalize',
            }}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <motion.div key="overview" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <Terminal logs={logs} />
        </motion.div>
      )}
      {tab === 'messages' && (
        <motion.div key="messages" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <DataViewer jobId={id} mode="messages" isForum={job.is_forum} />
        </motion.div>
      )}
      {tab === 'media' && (
        <motion.div key="media" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <DataViewer jobId={id} mode="media" />
        </motion.div>
      )}
    </div>
  )
}
