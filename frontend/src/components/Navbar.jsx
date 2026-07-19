import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Crosshair, User } from 'lucide-react'
import { KofiButton } from './KofiButton'
import { authApi } from '../api/client'

const navLinks = [
  { to: '/', label: 'Dashboard' },
  { to: '/jobs', label: 'Jobs' },
  { to: '/data', label: 'Data' },
  { to: '/album-reposter', label: 'Albums' },
  { to: '/lookup', label: 'Lookup' },
  { to: '/automation', label: 'Automation' },
  { to: '/settings', label: 'Settings' },
]

export function Navbar({ wsConnected }) {
  const location = useLocation()
  const [tgStatus, setTgStatus] = useState(null)

  useEffect(() => {
    const check = async () => {
      try {
        const { data } = await authApi.accountStatus()
        setTgStatus(data)
      } catch (_) {
        setTgStatus(null)
      }
    }
    check()
    const interval = setInterval(check, 30000)
    return () => clearInterval(interval)
  }, [])

  const activeAccount = tgStatus?.accounts?.find((a) => a.valid)

  return (
    <nav style={{
      height: 56,
      background: 'var(--bg-surface)',
      borderBottom: '1px solid var(--border)',
      display: 'flex',
      alignItems: 'center',
      padding: '0 1.5rem',
      gap: '2rem',
      position: 'sticky',
      top: 0,
      zIndex: 100,
      backdropFilter: 'blur(12px)',
    }}>
      <Link to="/" style={{
        display: 'flex',
        alignItems: 'center',
        gap: '0.55rem',
        textDecoration: 'none',
        color: 'var(--text-primary)',
      }}>
        <div style={{
          width: 28,
          height: 28,
          background: 'linear-gradient(135deg, var(--accent) 0%, var(--cyan) 100%)',
          borderRadius: 7,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          boxShadow: '0 0 12px var(--accent-glow)',
        }}>
          <Crosshair size={16} color="#fff" strokeWidth={2.5} />
        </div>
        <span style={{ fontWeight: 700, fontSize: '1.05rem', letterSpacing: '-0.02em' }}>
          Harrier
        </span>
      </Link>

      <div style={{ display: 'flex', gap: '0.25rem', flex: 1 }}>
        {navLinks.map(({ to, label }) => {
          const active = location.pathname === to || (to !== '/' && location.pathname.startsWith(to))
          return (
            <Link
              key={to}
              to={to}
              style={{
                padding: '0.35rem 0.85rem',
                borderRadius: 'var(--radius-sm)',
                fontSize: '0.875rem',
                fontWeight: active ? 600 : 400,
                color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
                background: active ? 'var(--bg-elevated)' : 'transparent',
                textDecoration: 'none',
                transition: 'all 0.12s',
              }}
            >
              {label}
            </Link>
          )
        })}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem',
          padding: '0.3rem 0.7rem',
          borderRadius: 'var(--radius-sm)',
          background: 'var(--bg-elevated)',
          border: '1px solid var(--border)',
          fontSize: '0.75rem',
        }}>
          <span style={{
            width: 6, height: 6, borderRadius: '50%', flexShrink: 0,
            background: activeAccount ? 'var(--success)' : 'var(--text-muted)',
            animation: activeAccount ? 'pulse-dot 2s infinite' : 'none',
          }} />
          {activeAccount ? (
            <span style={{ color: 'var(--text-secondary)' }}>
              {activeAccount.username ? `@${activeAccount.username}` : activeAccount.display_name}
            </span>
          ) : (
            <Link to="/settings" style={{ color: 'var(--text-muted)', textDecoration: 'none' }}>
              No account
            </Link>
          )}
        </div>

        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.4rem',
          fontSize: '0.72rem',
          color: wsConnected ? 'var(--success)' : 'var(--text-muted)',
        }}>
          <span style={{
            width: 5, height: 5, borderRadius: '50%',
            background: wsConnected ? 'var(--success)' : 'var(--text-muted)',
          }} />
          {wsConnected ? 'Live' : 'Offline'}
        </div>

        <KofiButton />
      </div>
    </nav>
  )
}
