import { useState, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Search, X, ZoomIn } from 'lucide-react'
import { lookupApi, authApi } from '../api/client'
import { useToast } from './Toast'

const BADGES = [
  { key: 'is_verified', label: 'Verified', color: 'var(--cyan)' },
  { key: 'is_premium', label: 'Premium', color: 'var(--warning)' },
  { key: 'is_bot', label: 'Bot', color: 'var(--text-accent)' },
  { key: 'is_fake', label: 'Fake', color: 'var(--danger)' },
  { key: 'is_scam', label: 'Scam', color: 'var(--danger)' },
]

function PhotoZoom({ src, onClose }) {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(0,0,0,0.88)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        cursor: 'zoom-out',
      }}
    >
      <motion.img
        src={src}
        initial={{ scale: 0.85 }}
        animate={{ scale: 1 }}
        style={{ maxWidth: '90vw', maxHeight: '90vh', borderRadius: 'var(--radius)', objectFit: 'contain' }}
        onClick={(e) => e.stopPropagation()}
      />
      <button
        onClick={onClose}
        style={{
          position: 'absolute', top: '1.5rem', right: '1.5rem',
          background: 'rgba(255,255,255,0.1)', border: 'none',
          borderRadius: '50%', width: 36, height: 36,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          cursor: 'pointer', color: '#fff',
        }}
      >
        <X size={18} />
      </button>
    </motion.div>
  )
}

export function LookupPage() {
  const [sessions, setSessions] = useState([])
  const [selectedPhone, setSelectedPhone] = useState('')
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [zoom, setZoom] = useState(null)
  const { toast } = useToast()

  useEffect(() => {
    authApi.getSessions().then(({ data }) => {
      setSessions(data)
      if (data.length > 0) setSelectedPhone(data[0].phone)
    }).catch(() => {})
  }, [])

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!query.trim() || !selectedPhone) return
    setLoading(true)
    setResult(null)
    try {
      const { data } = await lookupApi.search(query.trim(), selectedPhone)
      setResult(data)
    } catch (err) {
      toast('Lookup failed', err.response?.data?.detail || 'Could not find user', 'error')
    }
    setLoading(false)
  }

  const fullName = result ? [result.first_name, result.last_name].filter(Boolean).join(' ') : ''

  return (
    <div style={{ maxWidth: 800, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div>
        <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.2rem' }}>
          User Lookup
        </h1>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
          Look up Telegram users by phone number or username. Phone lookups work by temporarily importing the number as a Telegram contact via the API, then immediately deleting it.
        </p>
      </div>

      <form onSubmit={handleSearch} style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
        {sessions.length > 1 && (
          <select
            value={selectedPhone}
            onChange={(e) => setSelectedPhone(e.target.value)}
            style={{ width: 'auto', fontSize: '0.875rem' }}
          >
            {sessions.map((s) => (
              <option key={s.phone} value={s.phone}>{s.display_name || s.phone}</option>
            ))}
          </select>
        )}
        <input
          type="text"
          placeholder="+12025550123 or @username"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ flex: 1, minWidth: 220, fontSize: '0.875rem' }}
          disabled={loading}
          autoFocus
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={loading || !query.trim() || !selectedPhone}
        >
          {loading ? 'Searching…' : <><Search size={15} /> Search</>}
        </button>
      </form>

      <AnimatePresence>
        {loading && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}
          >
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 60, borderRadius: 'var(--radius-sm)' }} />
            ))}
          </motion.div>
        )}

        {result && !loading && (
          <motion.div
            key="result"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className="card"
            style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}
          >
            <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-start' }}>
              {result.photos.length > 0 ? (
                <img
                  src={result.photos[0]}
                  alt="avatar"
                  onClick={() => setZoom(result.photos[0])}
                  style={{
                    width: 72, height: 72, borderRadius: '50%',
                    objectFit: 'cover', cursor: 'zoom-in',
                    border: '2px solid var(--border)',
                    flexShrink: 0,
                  }}
                />
              ) : (
                <div style={{
                  width: 72, height: 72, borderRadius: '50%',
                  background: 'var(--bg-elevated)',
                  border: '2px solid var(--border)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: '1.5rem', color: 'var(--text-muted)',
                  flexShrink: 0,
                }}>
                  {(result.first_name?.[0] || '?').toUpperCase()}
                </div>
              )}

              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.3rem' }}>
                  <span style={{ fontWeight: 700, fontSize: '1.1rem' }}>{fullName || 'Unknown'}</span>
                  {BADGES.filter((b) => result[b.key]).map((b) => (
                    <span key={b.key} style={{
                      fontSize: '0.7rem', fontWeight: 600, padding: '0.15rem 0.5rem',
                      borderRadius: 99, background: b.color + '22', color: b.color,
                      border: `1px solid ${b.color}44`,
                    }}>{b.label}</span>
                  ))}
                </div>
                {result.username && (
                  <div style={{ fontSize: '0.875rem', color: 'var(--text-accent)' }}>@{result.username}</div>
                )}
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem' }}>
              {[
                { label: 'User ID', value: result.id },
                { label: 'Phone', value: result.phone || 'Hidden' },
                { label: 'Last seen', value: result.last_seen },
                { label: 'Photos', value: result.photos.length },
              ].map(({ label, value }) => (
                <div key={label} style={{
                  padding: '0.75rem 1rem',
                  background: 'var(--bg-elevated)',
                  borderRadius: 'var(--radius-sm)',
                }}>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginBottom: '0.2rem' }}>{label}</div>
                  <div style={{ fontWeight: 600, fontSize: '0.9rem', wordBreak: 'break-all' }}>{String(value)}</div>
                </div>
              ))}
            </div>

            {result.bio && (
              <div style={{
                padding: '0.85rem 1rem',
                background: 'var(--bg-elevated)',
                borderRadius: 'var(--radius-sm)',
                fontSize: '0.875rem',
                lineHeight: 1.6,
                color: 'var(--text-secondary)',
                whiteSpace: 'pre-wrap',
              }}>
                {result.bio}
              </div>
            )}

            {result.photos.length > 0 && (
              <div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '0.6rem' }}>
                  Profile photos ({result.photos.length})
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  {result.photos.map((src, i) => (
                    <div
                      key={i}
                      onClick={() => setZoom(src)}
                      style={{
                        width: 80, height: 80,
                        borderRadius: 'var(--radius-sm)',
                        overflow: 'hidden',
                        cursor: 'zoom-in',
                        border: '1px solid var(--border)',
                        position: 'relative',
                        flexShrink: 0,
                      }}
                    >
                      <img src={src} alt={`photo ${i + 1}`} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                      <div style={{
                        position: 'absolute', inset: 0,
                        background: 'rgba(0,0,0,0)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        transition: 'background 0.15s',
                      }}
                        onMouseEnter={(e) => e.currentTarget.style.background = 'rgba(0,0,0,0.35)'}
                        onMouseLeave={(e) => e.currentTarget.style.background = 'rgba(0,0,0,0)'}
                      >
                        <ZoomIn size={18} color="#fff" style={{ opacity: 0, transition: 'opacity 0.15s' }}
                          onMouseEnter={(e) => e.currentTarget.style.opacity = '1'}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {zoom && <PhotoZoom src={zoom} onClose={() => setZoom(null)} />}
      </AnimatePresence>
    </div>
  )
}
