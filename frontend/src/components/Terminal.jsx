import { useEffect, useRef } from 'react'
import { Terminal as TermIcon } from 'lucide-react'

const levelColors = {
  info:    'var(--text-secondary)',
  warning: 'var(--warning)',
  error:   'var(--danger)',
  success: 'var(--success)',
}

const levelPrefixes = {
  info:    '›',
  warning: '⚠',
  error:   '✕',
  success: '✓',
}

export function Terminal({ logs }) {
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  return (
    <div style={{
      background: 'var(--bg-base)',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius)',
      overflow: 'hidden',
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: '0.5rem',
        padding: '0.6rem 1rem',
        borderBottom: '1px solid var(--border)',
        background: 'var(--bg-surface)',
      }}>
        <div style={{ display: 'flex', gap: '0.35rem' }}>
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#ef4444', opacity: 0.7 }} />
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#f59e0b', opacity: 0.7 }} />
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#10b981', opacity: 0.7 }} />
        </div>
        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginLeft: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
          <TermIcon size={12} /> Scraper Output
        </span>
      </div>

      <div style={{
        height: 280,
        overflowY: 'auto',
        padding: '0.75rem 1rem',
        fontFamily: 'var(--font-mono)',
        fontSize: '0.78rem',
        lineHeight: 1.7,
        display: 'flex',
        flexDirection: 'column',
        gap: '0.1rem',
      }}>
        {logs.length === 0 ? (
          <span style={{ color: 'var(--text-muted)' }}>Waiting for output...</span>
        ) : (
          logs.map((log, i) => (
            <div key={i} style={{ display: 'flex', gap: '0.6rem', alignItems: 'flex-start' }}>
              <span style={{ color: 'var(--text-muted)', userSelect: 'none', flexShrink: 0, width: 70, fontSize: '0.72rem' }}>
                {log.time}
              </span>
              <span style={{ color: levelColors[log.level] || levelColors.info, flexShrink: 0 }}>
                {levelPrefixes[log.level] || '›'}
              </span>
              <span style={{ color: log.level === 'info' ? 'var(--text-secondary)' : levelColors[log.level] }}>
                {log.message}
              </span>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  )
}
