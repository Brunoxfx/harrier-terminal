import { useState, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Radio, Users, Hash, Search, Plus, RefreshCw,
  Loader2, ChevronRight, Megaphone,
} from 'lucide-react'
import { channelsApi, authApi } from '../api/client'

export function ChannelList({ onStartJob }) {
  const [channels, setChannels] = useState([])
  const [sessions, setSessions] = useState([])
  const [selectedPhone, setSelectedPhone] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [loadedPhone, setLoadedPhone] = useState('')

  useEffect(() => {
    authApi.getSessions().then(({ data }) => {
      setSessions(data)
      if (data.length > 0) setSelectedPhone(data[0].phone)
    })
  }, [])

  useEffect(() => {
    if (selectedPhone && selectedPhone !== loadedPhone) load(false)
  }, [selectedPhone])

  const load = async (refresh = false) => {
    setLoading(true)
    setError('')
    try {
      const { data } = await channelsApi.list(selectedPhone, refresh)
      setChannels(data)
      setLoadedPhone(selectedPhone)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not load channels right now')
    }
    setLoading(false)
  }

  const filtered = channels.filter((c) => {
    const matchSearch = c.name.toLowerCase().includes(search.toLowerCase()) ||
      (c.username || '').toLowerCase().includes(search.toLowerCase())
    const matchFilter = filter === 'all' || c.type === filter || (filter === 'forum' && c.is_forum)
    return matchSearch && matchFilter
  })

  if (sessions.length === 0) return null

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
        <h2 style={{ fontWeight: 600, fontSize: '0.95rem', color: 'var(--text-secondary)' }}>
          Your Channels & Groups
        </h2>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          {sessions.length > 1 && (
            <select
              value={selectedPhone}
              onChange={(e) => setSelectedPhone(e.target.value)}
              style={{ width: 'auto', fontSize: '0.8rem', padding: '0.3rem 0.6rem' }}
            >
              {sessions.map((s) => (
                <option key={s.phone} value={s.phone}>
                  {s.display_name || s.phone}
                </option>
              ))}
            </select>
          )}
          <button className="btn btn-ghost btn-sm btn-icon" onClick={() => load(true)} disabled={loading} title="Refresh">
            <RefreshCw size={14} style={loading ? { animation: 'spin 0.8s linear infinite' } : {}} />
          </button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        <div style={{ position: 'relative', flex: 1, minWidth: 180 }}>
          <Search size={13} style={{
            position: 'absolute', left: '0.65rem', top: '50%', transform: 'translateY(-50%)',
            color: 'var(--text-muted)', pointerEvents: 'none',
          }} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search channels..."
            style={{ paddingLeft: '2rem', fontSize: '0.82rem' }}
          />
        </div>
        <div style={{ display: 'flex', gap: '0.25rem' }}>
          {[
            { key: 'all', label: 'All' },
            { key: 'channel', label: 'Channels' },
            { key: 'group', label: 'Groups' },
            { key: 'forum', label: 'Forums' },
          ].map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              style={{
                padding: '0.3rem 0.65rem',
                borderRadius: 99,
                fontSize: '0.75rem',
                fontWeight: 500,
                background: filter === key ? 'var(--bg-elevated)' : 'transparent',
                color: filter === key ? 'var(--text-primary)' : 'var(--text-muted)',
                border: filter === key ? '1px solid var(--border)' : '1px solid transparent',
                cursor: 'pointer',
                transition: 'all 0.12s',
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem', gap: '0.75rem', color: 'var(--text-muted)', fontSize: '0.875rem' }}>
          <Loader2 size={16} style={{ animation: 'spin 0.8s linear infinite' }} />
          Loading dialogs...
        </div>
      ) : error ? (
        <div style={{ padding: '1.25rem', color: 'var(--warning)', background: 'var(--warning-muted)', borderRadius: 'var(--radius)', fontSize: '0.85rem' }}>
          {error}
        </div>
      ) : filtered.length === 0 ? (
        <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.875rem', border: '1px dashed var(--border)', borderRadius: 'var(--radius)' }}>
          {channels.length === 0 ? 'No channels or groups found' : 'No results match your search'}
        </div>
      ) : (
        <div style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border)',
          borderRadius: 'var(--radius-lg)',
          overflow: 'hidden',
        }}>
          {filtered.map((ch, i) => (
            <motion.div
              key={ch.id}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: i * 0.01 }}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.9rem',
                padding: '0.75rem 1rem',
                borderBottom: i < filtered.length - 1 ? '1px solid var(--border-subtle)' : 'none',
                transition: 'background 0.1s',
                cursor: 'default',
              }}
              onMouseEnter={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
              onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
            >
              <div style={{
                width: 36, height: 36, borderRadius: '50%', flexShrink: 0,
                background: ch.type === 'channel' ? 'var(--accent-muted)' : 'var(--cyan-muted)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: ch.type === 'channel' ? 'var(--text-accent)' : 'var(--cyan)',
              }}>
                {ch.type === 'channel' ? <Megaphone size={16} /> : <Users size={16} />}
              </div>

              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.1rem' }}>
                  <span className="truncate" style={{ fontWeight: 600, fontSize: '0.875rem' }}>{ch.name}</span>
                  {ch.is_forum && (
                    <span className="badge" style={{ background: 'var(--cyan-muted)', color: 'var(--cyan)', fontSize: '0.65rem' }}>
                      <Hash size={9} /> Forum
                    </span>
                  )}
                </div>
                <div style={{ display: 'flex', gap: '0.75rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  <span className="mono">ID: {ch.id}</span>
                  {ch.username && <span>@{ch.username}</span>}
                  {ch.members_count != null && (
                    <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                      <Users size={10} /> {ch.members_count.toLocaleString()}
                    </span>
                  )}
                </div>
              </div>

              <button
                className="btn btn-primary btn-sm"
                onClick={() => onStartJob(ch, selectedPhone)}
                style={{ flexShrink: 0 }}
              >
                <Plus size={13} /> Scrape
              </button>
            </motion.div>
          ))}
        </div>
      )}

      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textAlign: 'right' }}>
        {filtered.length} of {channels.length} shown
      </div>
    </div>
  )
}
