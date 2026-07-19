import { useState, useEffect, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  ChevronLeft, Play, Pause, Square, RotateCcw, FastForward,
  Download, FileJson, FileSpreadsheet, Archive,
  MessageSquare, Image, Hash, Clock, AlertCircle,
  Send,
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
  const [continueMessageLimit, setContinueMessageLimit] = useState('')
  const [continueMediaLimit, setContinueMediaLimit] = useState('')
  const [continueMessageTouched, setContinueMessageTouched] = useState(false)
  const [continueMediaTouched, setContinueMediaTouched] = useState(false)
  const { toast } = useToast()

  const load = useCallback(async () => {
    try {
      const { data } = await jobsApi.get(id)
      setJob(data)
      const opts = JSON.parse(data.options || '{}')
      if (!continueMessageTouched && opts.message_limit) setContinueMessageLimit(String(opts.message_limit))
      if (!continueMediaTouched && opts.media_limit) setContinueMediaLimit(String(opts.media_limit))
    } catch (_) {}
  }, [id, continueMessageTouched, continueMediaTouched])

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

  const act = async (action, options = null) => {
    setActing(true)
    try {
      await jobsApi.patch(id, action, options)
      await load()
    } catch (err) {
      toast('Error', err.response?.data?.detail || 'Action failed', 'error')
    }
    setActing(false)
  }

  const resendMedia = async () => {
    const destination = jobOptions.destination_channel || ''
    if (!destination) {
      toast('Destination missing', 'This job does not have a destination channel saved', 'error')
      return
    }
    setActing(true)
    try {
      await jobsApi.repostMedia(id, {
        destination,
        skip_duplicates: true,
      })
      toast('Resend queued', 'Harrier will send saved media that has not been posted yet', 'success')
    } catch (err) {
      toast('Error', err.response?.data?.detail || 'Could not queue media resend', 'error')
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
  const jobOptions = (() => {
    try { return JSON.parse(job.options || '{}') } catch { return {} }
  })()
  const canContinue = ['completed', 'stopped', 'failed'].includes(job.status)
  const continueMessageLimitValue = parseInt(continueMessageLimit) || 0
  const continueMediaLimitValue = parseInt(continueMediaLimit) || 0
  const continueOptions = {
    message_limit: continueMessageLimitValue,
    media_limit: continueMediaLimitValue,
  }
  const continueDisabled = acting || (continueMediaLimitValue > 0 && continueMediaLimitValue <= (job.progress_media || 0))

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

      {canContinue && (
        <div className="card" style={{ padding: '1rem', display: 'grid', gridTemplateColumns: '1fr auto', gap: '1rem', alignItems: 'end' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1rem' }}>
            <div className="form-group">
              <label className="label">Messages to scan now</label>
              <input
                type="number"
                min="0"
                value={continueMessageLimit}
                onChange={(e) => {
                  setContinueMessageTouched(true)
                  setContinueMessageLimit(e.target.value)
                }}
                placeholder="0 or empty = unlimited"
              />
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                This controls how many new messages this continuation can scan.
                {jobOptions.message_limit ? ` Current saved limit: ${jobOptions.message_limit}.` : ''}
              </div>
            </div>
            <div className="form-group">
              <label className="label">Total media target</label>
              <input
                type="number"
                min="0"
                value={continueMediaLimit}
                onChange={(e) => {
                  const value = e.target.value
                  setContinueMediaTouched(true)
                  setContinueMediaLimit(value)
                  if (!continueMessageTouched) setContinueMessageLimit(value)
                }}
                placeholder="0 or empty = unlimited"
              />
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Current progress is {job.progress_media || 0} media. Set a total target above that number to continue from the saved watermark.
                {jobOptions.media_limit ? ` Current saved limit: ${jobOptions.media_limit}.` : ''}
              </div>
            </div>
          </div>
          <button
            className="btn btn-primary"
            onClick={() => act('continue', continueOptions)}
            disabled={continueDisabled}
          >
            <FastForward size={14} /> Continue Job
          </button>
          <div style={{ gridColumn: '1 / -1', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            Example: if the job already downloaded 10 media and you want it to reach 100, set both fields to 100, or set messages to 0 for unlimited scanning.
          </div>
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
        {canContinue && (
          <button className="btn btn-primary btn-sm" onClick={() => act('continue', continueOptions)} disabled={continueDisabled}>
            <FastForward size={13} /> Continue
          </button>
        )}
        {canContinue && (
          <button className="btn btn-secondary btn-sm" onClick={() => act('restart')} disabled={acting}>
            <RotateCcw size={13} /> Restart
          </button>
        )}
        {canContinue && jobOptions.destination_channel && (
          <button className="btn btn-secondary btn-sm" onClick={resendMedia} disabled={acting}>
            <Send size={13} /> Resend Media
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
