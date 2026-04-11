import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  Play, Pause, Square, RotateCcw, Trash2, ChevronRight,
  MessageSquare, Image, Hash, Calendar, Timer, FastForward,
} from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import { jobsApi } from '../api/client'
import { useToast } from './Toast'
import clsx from 'clsx'

function useCountdown(nextCycleAt) {
  const [remaining, setRemaining] = useState(null)

  useEffect(() => {
    if (!nextCycleAt) { setRemaining(null); return }
    const tick = () => {
      const diff = Math.max(0, Math.round((nextCycleAt - Date.now()) / 1000))
      setRemaining(diff)
    }
    tick()
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [nextCycleAt])

  return remaining
}

const STATUS_CONFIG = {
  pending:   { label: 'Pending',   cls: 'badge-pending',   dot: 'var(--text-accent)' },
  running:   { label: 'Running',   cls: 'badge-running',   dot: 'var(--success)' },
  paused:    { label: 'Paused',    cls: 'badge-paused',    dot: 'var(--warning)' },
  waiting:   { label: 'Waiting',   cls: 'badge-paused',    dot: 'var(--warning)' },
  stopped:   { label: 'Stopped',   cls: 'badge-stopped',   dot: 'var(--text-muted)' },
  completed: { label: 'Completed', cls: 'badge-completed', dot: 'var(--cyan)' },
  failed:    { label: 'Failed',    cls: 'badge-failed',    dot: 'var(--danger)' },
}

export function JobCard({ job, onAction }) {
  const [acting, setActing] = useState(false)
  const { toast } = useToast()
  const cfg = STATUS_CONFIG[job.status] || STATUS_CONFIG.pending
  const countdown = useCountdown(job.status === 'waiting' ? job.next_cycle_at : null)

  const act = async (action) => {
    setActing(true)
    try {
      await jobsApi.patch(job.id, action)
      onAction()
    } catch (err) {
      toast('Error', err.response?.data?.detail || 'Action failed', 'error')
    }
    setActing(false)
  }

  const handleDelete = async () => {
    if (!confirm(`Delete job for "${job.channel_title || job.channel_target}"?`)) return
    try {
      await jobsApi.delete(job.id)
      onAction()
      toast('Deleted', 'Job removed', 'info')
    } catch (err) {
      toast('Error', err.response?.data?.detail || 'Could not delete', 'error')
    }
  }

  const progress = job.total_messages > 0
    ? Math.round((job.progress_messages / job.total_messages) * 100)
    : null

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="card"
      style={{ padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '0.3rem' }}>
            <span
              className={`badge ${cfg.cls}`}
              style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}
            >
              <span style={{
                width: 5, height: 5, borderRadius: '50%',
                background: cfg.dot,
                animation: job.status === 'running' ? 'pulse-dot 1.5s infinite' : 'none',
              }} />
              {cfg.label}
            </span>
            {job.is_forum ? (
              <span className="badge" style={{ background: 'var(--cyan-muted)', color: 'var(--cyan)' }}>
                <Hash size={9} /> Forum
              </span>
            ) : null}
          </div>
          <div className="truncate" style={{ fontWeight: 600, fontSize: '0.975rem' }}>
            {job.channel_title || job.channel_target}
          </div>
          <div className="truncate" style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
            {job.channel_target}
          </div>
        </div>
        <Link to={`/jobs/${job.id}`} style={{ color: 'var(--text-muted)', display: 'flex', alignItems: 'center' }}>
          <ChevronRight size={18} />
        </Link>
      </div>

      <div style={{ display: 'flex', gap: '1.25rem' }}>
        <Stat icon={<MessageSquare size={12} />} label="Messages" value={job.progress_messages || 0} />
        <Stat icon={<Image size={12} />} label="Media" value={job.progress_media || 0} />
        {(job.started_at || job.created_at) && (
          <Stat
            icon={<Calendar size={12} />}
            label="Started"
            value={formatDistanceToNow(new Date(job.started_at || job.created_at), { addSuffix: true })}
          />
        )}
      </div>

      {job.status === 'waiting' && countdown !== null && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: '0.6rem',
          padding: '0.6rem 0.85rem',
          background: 'var(--warning-muted)',
          borderRadius: 'var(--radius-sm)',
          fontSize: '0.8rem',
          color: 'var(--warning)',
        }}>
          <Timer size={13} style={{ flexShrink: 0 }} />
          <div style={{ flex: 1 }}>
            Next cycle in <strong>{countdown}s</strong>
          </div>
          <div style={{
            height: 3, flex: 1, maxWidth: 80,
            background: 'var(--border)', borderRadius: 99, overflow: 'hidden',
          }}>
            {(() => {
              const opts = (() => { try { return JSON.parse(job.options || '{}') } catch { return {} } })()
              const total = opts.continuous_interval || 300
              const pct = Math.min(100, Math.round((1 - countdown / total) * 100))
              return (
                <motion.div
                  animate={{ width: `${pct}%` }}
                  transition={{ duration: 0.9 }}
                  style={{ height: '100%', background: 'var(--warning)', borderRadius: 99 }}
                />
              )
            })()}
          </div>
        </div>
      )}

      {progress !== null && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
            <span>Progress</span><span>{progress}%</span>
          </div>
          <div style={{ height: 4, background: 'var(--bg-elevated)', borderRadius: 99, overflow: 'hidden' }}>
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${progress}%` }}
              style={{ height: '100%', background: 'linear-gradient(90deg, var(--accent), var(--cyan))', borderRadius: 99 }}
            />
          </div>
        </div>
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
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
        {['completed', 'stopped', 'failed', 'waiting'].includes(job.status) && (
          <button className="btn btn-danger btn-sm" onClick={handleDelete} disabled={acting}>
            <Trash2 size={13} /> Delete
          </button>
        )}
        <Link to={`/jobs/${job.id}`} className="btn btn-ghost btn-sm" style={{ marginLeft: 'auto' }}>
          View Details <ChevronRight size={13} />
        </Link>
      </div>
    </motion.div>
  )
}

function Stat({ icon, label, value }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.15rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.72rem', color: 'var(--text-muted)' }}>
        {icon} {label}
      </div>
      <div style={{ fontSize: '0.9rem', fontWeight: 600, color: 'var(--text-primary)' }}>
        {typeof value === 'number' ? value.toLocaleString() : value}
      </div>
    </div>
  )
}
