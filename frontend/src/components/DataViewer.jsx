import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  ChevronLeft, ChevronRight, Filter, Image, FileVideo,
  FileAudio, File, MessageSquare, Hash,
} from 'lucide-react'
import { format } from 'date-fns'
import { jobsApi } from '../api/client'

const PAGE_SIZE = 50

function safeFormat(dateStr) {
  if (!dateStr) return ''
  try {
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return ''
    return format(d, 'MMM d, HH:mm')
  } catch {
    return ''
  }
}

function mediaIcon(type) {
  if (type === 'photo') return <Image size={13} />
  if (type === 'video') return <FileVideo size={13} />
  if (type === 'audio') return <FileAudio size={13} />
  return <File size={13} />
}

function formatBytes(b) {
  if (!b) return ''
  if (b < 1024) return `${b} B`
  if (b < 1048576) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1048576).toFixed(1)} MB`
}

export function DataViewer({ jobId, mode = 'messages', isForum = false }) {
  const [data, setData] = useState({ total: 0, items: [] })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [topics, setTopics] = useState([])
  const [topicFilter, setTopicFilter] = useState('')
  const [mediaOnly, setMediaOnly] = useState(false)

  useEffect(() => {
    if (isForum && mode === 'messages') {
      jobsApi.getTopics(jobId).then(({ data }) => setTopics(data))
    }
  }, [jobId, isForum, mode])

  useEffect(() => {
    setLoading(true)
    const fn = mode === 'messages'
      ? jobsApi.getMessages(jobId, page, PAGE_SIZE, topicFilter || null, mediaOnly)
      : jobsApi.getMedia(jobId, page, PAGE_SIZE)
    fn.then(({ data }) => { setData(data); setLoading(false) }).catch(() => setLoading(false))
  }, [jobId, page, topicFilter, mediaOnly, mode])

  const totalPages = Math.ceil(data.total / PAGE_SIZE)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
        <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          {data.total.toLocaleString()} {mode === 'messages' ? 'messages' : 'files'}
        </div>
        {mode === 'messages' && !!isForum && topics.length > 0 && (
          <select
            value={topicFilter}
            onChange={(e) => { setTopicFilter(e.target.value); setPage(1) }}
            style={{ width: 'auto', fontSize: '0.82rem', padding: '0.3rem 0.6rem' }}
          >
            <option value="">All topics</option>
            {topics.map((t) => (
              <option key={t.id} value={t.title}>{t.title}</option>
            ))}
          </select>
        )}
        {mode === 'messages' && (
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.82rem', cursor: 'pointer', color: 'var(--text-secondary)' }}>
            <input type="checkbox" checked={mediaOnly} onChange={(e) => { setMediaOnly(e.target.checked); setPage(1) }} />
            Media only
          </label>
        )}
      </div>

      {loading ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {[...Array(8)].map((_, i) => (
            <div key={i} className="skeleton" style={{ height: 56, borderRadius: 'var(--radius-sm)' }} />
          ))}
        </div>
      ) : data.items.length === 0 ? (
        <div style={{
          padding: '3rem', textAlign: 'center',
          color: 'var(--text-muted)', fontSize: '0.875rem',
          border: '1px dashed var(--border)', borderRadius: 'var(--radius)',
        }}>
          No {mode} yet. Scraping will populate this view in real time.
        </div>
      ) : (
        <div style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border)',
          borderRadius: 'var(--radius)',
          overflow: 'hidden',
        }}>
          {mode === 'messages' ? (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
              <thead>
                <tr style={{ background: 'var(--bg-elevated)', borderBottom: '1px solid var(--border)' }}>
                  {['ID', 'Date', !!isForum ? 'Topic' : null, 'Sender', 'Text', 'Type'].filter(Boolean).map((h) => (
                    <th key={h} style={{ padding: '0.6rem 0.9rem', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((row, i) => (
                  <motion.tr
                    key={row.id}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: i * 0.015 }}
                    style={{
                      borderBottom: '1px solid var(--border-subtle)',
                      transition: 'background 0.1s',
                    }}
                    onMouseEnter={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
                    onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
                  >
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', fontSize: '0.75rem' }}>
                      {row.tg_message_id}
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {safeFormat(row.date)}
                    </td>
                    {!!isForum && (
                      <td style={{ padding: '0.55rem 0.9rem' }}>
                        {row.topic_title ? (
                          <span style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', color: 'var(--cyan)', fontSize: '0.78rem' }}>
                            <Hash size={11} /> {row.topic_title}
                          </span>
                        ) : ''}
                      </td>
                    )}
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)', maxWidth: 140 }}>
                      <div className="truncate">{row.sender_name || ''}</div>
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', maxWidth: 340 }}>
                      <div className="truncate" style={{ color: row.text ? 'var(--text-primary)' : 'var(--text-muted)' }}>
                        {row.text || <span style={{ fontStyle: 'italic' }}>No text</span>}
                      </div>
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem' }}>
                      {row.media_type ? (
                        <span style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', color: 'var(--text-accent)', fontSize: '0.78rem' }}>
                          {mediaIcon(row.media_type)} {row.media_type}
                        </span>
                      ) : (
                        <span style={{ color: 'var(--text-muted)', fontSize: '0.78rem' }}>text</span>
                      )}
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
              <thead>
                <tr style={{ background: 'var(--bg-elevated)', borderBottom: '1px solid var(--border)' }}>
                  {['Type', 'Filename', 'Size', 'Dimensions', 'Duration', 'Downloaded'].map((h) => (
                    <th key={h} style={{ padding: '0.6rem 0.9rem', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((row, i) => (
                  <motion.tr
                    key={row.id}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: i * 0.015 }}
                    style={{ borderBottom: '1px solid var(--border-subtle)' }}
                    onMouseEnter={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
                    onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
                  >
                    <td style={{ padding: '0.55rem 0.9rem' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: 'var(--text-accent)', fontSize: '0.78rem' }}>
                        {mediaIcon(row.file_type)} {row.file_type || ''}
                      </span>
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', maxWidth: 260 }}>
                      <div className="truncate mono" style={{ color: 'var(--text-primary)' }}>{row.file_name || ''}</div>
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {formatBytes(row.file_size)}
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {row.width && row.height ? `${row.width}×${row.height}` : ''}
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)' }}>
                      {row.duration ? `${row.duration}s` : ''}
                    </td>
                    <td style={{ padding: '0.55rem 0.9rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {safeFormat(row.downloaded_at)}
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {totalPages > 1 && (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.75rem' }}>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
          >
            <ChevronLeft size={14} />
          </button>
          <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            Page {page} of {totalPages}
          </span>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages}
          >
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  )
}
