import { useState, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { X, Plus, Loader2, Download, FileText, Layers, RefreshCw, Clock, Send } from 'lucide-react'
import { jobsApi, authApi } from '../api/client'
import { useToast } from './Toast'

export function NewJobModal({ open, onClose, onCreated, prefill = {} }) {
  const [channel, setChannel] = useState('')
  const [sessionPhone, setSessionPhone] = useState('')
  const [sessions, setSessions] = useState([])
  const [downloadMedia, setDownloadMedia] = useState(true)
  const [scrapeText, setScrapeText] = useState(true)
  const [messageLimit, setMessageLimit] = useState('')
  const [mediaLimit, setMediaLimit] = useState('')
  const [sendToDestination, setSendToDestination] = useState(false)
  const [destinationChannel, setDestinationChannel] = useState('')
  const [continuous, setContinuous] = useState(false)
  const [continuousInterval, setContinuousInterval] = useState(300)
  const [loading, setLoading] = useState(false)
  const { toast } = useToast()

  useEffect(() => {
    if (open) {
      setChannel(prefill.channel || '')
      authApi.getSessions().then(({ data }) => {
        setSessions(data)
        const phone = prefill.phone || (data.length > 0 ? data[0].phone : '')
        setSessionPhone(phone)
      })
    }
  }, [open])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!channel.trim() || !sessionPhone) return
    if (sendToDestination && !destinationChannel.trim()) {
      toast('Destination required', 'Add a destination channel before starting the job', 'error')
      return
    }
    setLoading(true)
    try {
      const { data } = await jobsApi.create(channel.trim(), sessionPhone, {
        download_media: downloadMedia,
        scrape_text: scrapeText,
        message_limit: messageLimit ? parseInt(messageLimit) : 0,
        media_limit: mediaLimit ? parseInt(mediaLimit) : 0,
        send_to_destination: sendToDestination,
        destination_channel: sendToDestination ? destinationChannel.trim() : '',
        continuous,
        continuous_interval: continuousInterval,
      })
      toast('Job started', `Scraping ${channel.trim()}`, 'success')
      onCreated(data.job_id)
      onClose()
      setChannel('')
      setMediaLimit('')
      setSendToDestination(false)
      setDestinationChannel('')
    } catch (err) {
      toast('Failed', err.response?.data?.detail || 'Could not start job', 'error')
    }
    setLoading(false)
  }

  return (
    <AnimatePresence>
      {open && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 500,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          padding: '1rem',
        }}>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.65)', backdropFilter: 'blur(4px)' }}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 16 }}
            transition={{ duration: 0.2 }}
            style={{ position: 'relative', width: '100%', maxWidth: 480 }}
          >
            <div className="card" style={{ padding: '1.75rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.5rem' }}>
                <div>
                  <h2 style={{ fontWeight: 700, fontSize: '1.1rem', marginBottom: '0.15rem' }}>New Scraping Job</h2>
                  <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>Configure channel and scraping options</p>
                </div>
                <button className="btn btn-ghost btn-icon" onClick={onClose}><X size={18} /></button>
              </div>

              <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
                <div className="form-group">
                  <label className="label">Channel / Username / Link</label>
                  <input
                    value={channel}
                    onChange={(e) => setChannel(e.target.value)}
                    placeholder="@channel, t.me/channel, or channel ID"
                    autoFocus
                    required
                  />
                </div>

                <div className="form-group">
                  <label className="label">Session Account</label>
                  {sessions.length === 0 ? (
                    <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', padding: '0.5rem 0' }}>
                      No sessions. Authenticate first in Settings.
                    </div>
                  ) : (
                    <select value={sessionPhone} onChange={(e) => setSessionPhone(e.target.value)}>
                      {sessions.map((s) => (
                        <option key={s.phone} value={s.phone}>
                          {s.display_name || s.phone} ({s.phone})
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                <div style={{
                  background: 'var(--bg-elevated)',
                  borderRadius: 'var(--radius)',
                  padding: '1rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.85rem',
                }}>
                  <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    Options
                  </div>

                  <Toggle
                    icon={<Download size={14} />}
                    label="Download media files"
                    description="Photos, videos, documents"
                    checked={downloadMedia}
                    onChange={(checked) => {
                      setDownloadMedia(checked)
                      if (!checked) {
                        setMediaLimit('')
                        setSendToDestination(false)
                        setDestinationChannel('')
                      }
                    }}
                  />
                  <Toggle
                    icon={<FileText size={14} />}
                    label="Scrape message text"
                    description="Save message content to database"
                    checked={scrapeText}
                    onChange={setScrapeText}
                  />

                  <div className="form-group">
                    <label className="label" style={{ marginBottom: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <Layers size={13} /> Message limit
                    </label>
                    <input
                      value={messageLimit}
                      onChange={(e) => setMessageLimit(e.target.value)}
                      placeholder="Leave empty for all messages"
                      type="number"
                      min="1"
                      style={{ marginTop: '0.5rem' }}
                    />
                  </div>

                  <div className="form-group">
                    <label className="label" style={{ marginBottom: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <Download size={13} /> Media limit
                    </label>
                    <input
                      value={mediaLimit}
                      onChange={(e) => setMediaLimit(e.target.value)}
                      placeholder="Stop after this many media files"
                      type="number"
                      min="1"
                      disabled={!downloadMedia}
                      style={{ marginTop: '0.5rem', opacity: downloadMedia ? 1 : 0.55 }}
                    />
                  </div>

                  <Toggle
                    icon={<Send size={14} />}
                    label="Send media to destination"
                    description="After downloading the selected amount, post files to another channel"
                    checked={sendToDestination}
                    onChange={setSendToDestination}
                    disabled={!downloadMedia}
                  />

                  {sendToDestination && (
                    <div className="form-group">
                      <label className="label" style={{ marginBottom: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <Send size={13} /> Destination channel
                      </label>
                      <input
                        value={destinationChannel}
                        onChange={(e) => setDestinationChannel(e.target.value)}
                        placeholder="@destination, t.me/destination, or channel ID"
                        required={sendToDestination}
                        style={{ marginTop: '0.5rem' }}
                      />
                    </div>
                  )}

                  <Toggle
                    icon={<RefreshCw size={14} />}
                    label="Continuous scraping"
                    description="Automatically re-scrape for new messages after completion"
                    checked={continuous}
                    onChange={setContinuous}
                  />

                  {continuous && (
                    <div className="form-group">
                      <label className="label" style={{ marginBottom: 0, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <Clock size={13} /> Interval between cycles (seconds)
                      </label>
                      <input
                        value={continuousInterval}
                        onChange={(e) => setContinuousInterval(parseInt(e.target.value) || 300)}
                        type="number"
                        min="30"
                        style={{ marginTop: '0.5rem' }}
                      />
                    </div>
                  )}
                </div>

                <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.25rem' }}>
                  <button type="button" className="btn btn-secondary" onClick={onClose} style={{ flex: 1, justifyContent: 'center' }}>
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={loading || !channel.trim() || !sessionPhone || (sendToDestination && !destinationChannel.trim())}
                    style={{ flex: 1, justifyContent: 'center' }}
                  >
                    {loading ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <Plus size={15} />}
                    {loading ? 'Starting...' : 'Start Job'}
                  </button>
                </div>
              </form>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}

function Toggle({ icon, label, description, checked, onChange, disabled = false }) {
  return (
    <label style={{
      display: 'flex',
      alignItems: 'center',
      gap: '0.75rem',
      cursor: disabled ? 'not-allowed' : 'pointer',
      userSelect: 'none',
      opacity: disabled ? 0.55 : 1,
    }}>
      <div style={{
        width: 36, height: 20,
        borderRadius: 99,
        background: checked && !disabled ? 'var(--accent)' : 'var(--border)',
        position: 'relative',
        transition: 'background 0.15s',
        flexShrink: 0,
      }}>
        <div style={{
          position: 'absolute',
          top: 3, left: checked ? 19 : 3,
          width: 14, height: 14,
          borderRadius: '50%',
          background: '#fff',
          transition: 'left 0.15s',
        }} />
        <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)}
          style={{ position: 'absolute', opacity: 0, width: 0, height: 0 }} />
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.875rem', fontWeight: 500, color: 'var(--text-primary)' }}>
          {icon} {label}
        </div>
        {description && <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 1 }}>{description}</div>}
      </div>
    </label>
  )
}
