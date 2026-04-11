import { useState, useCallback, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { CheckCircle, AlertTriangle, XCircle, Info, X } from 'lucide-react'

const icons = {
  success: <CheckCircle size={16} />,
  warning: <AlertTriangle size={16} />,
  error: <XCircle size={16} />,
  info: <Info size={16} />,
}

const colors = {
  success: 'var(--success)',
  warning: 'var(--warning)',
  error: 'var(--danger)',
  info: 'var(--text-accent)',
}

let _addToast = null

export function useToast() {
  const add = useCallback((title, body, variant = 'info') => {
    _addToast?.({ title, body, variant, id: Date.now() })
  }, [])
  return { toast: add }
}

export function ToastContainer() {
  const [toasts, setToasts] = useState([])

  useEffect(() => {
    _addToast = (t) => {
      setToasts((prev) => [...prev.slice(-4), t])
      setTimeout(() => setToasts((p) => p.filter((x) => x.id !== t.id)), 5000)
    }
    return () => { _addToast = null }
  }, [])

  const dismiss = (id) => setToasts((p) => p.filter((x) => x.id !== id))

  return (
    <div style={{
      position: 'fixed',
      bottom: '1.5rem',
      right: '1.5rem',
      zIndex: 9999,
      display: 'flex',
      flexDirection: 'column',
      gap: '0.6rem',
    }}>
      <AnimatePresence>
        {toasts.map((t) => (
          <motion.div
            key={t.id}
            initial={{ opacity: 0, x: 40, scale: 0.95 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: 40, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            style={{
              background: 'var(--bg-card)',
              border: `1px solid var(--border)`,
              borderLeft: `3px solid ${colors[t.variant] || colors.info}`,
              borderRadius: 'var(--radius)',
              padding: '0.85rem 1rem',
              minWidth: 280,
              maxWidth: 360,
              display: 'flex',
              alignItems: 'flex-start',
              gap: '0.75rem',
              boxShadow: 'var(--shadow-lg)',
            }}
          >
            <span style={{ color: colors[t.variant] || colors.info, marginTop: 2, flexShrink: 0 }}>
              {icons[t.variant] || icons.info}
            </span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontWeight: 600, fontSize: '0.875rem', marginBottom: t.body ? '0.2rem' : 0 }}>
                {t.title}
              </div>
              {t.body && (
                <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: 1.4 }}>
                  {t.body}
                </div>
              )}
            </div>
            <button className="btn-ghost btn-icon" onClick={() => dismiss(t.id)} style={{ padding: '0.15rem', marginTop: '-2px' }}>
              <X size={14} />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
