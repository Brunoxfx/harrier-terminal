import { Coffee } from 'lucide-react'

export function KofiButton({ compact = false }) {
  return (
    <a
      href="https://ko-fi.com/skuggrev"
      target="_blank"
      rel="noopener noreferrer"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: compact ? '0' : '0.5rem',
        padding: compact ? '0.45rem' : '0.45rem 0.85rem',
        background: 'linear-gradient(135deg, #ff5e5b 0%, #ff8c42 100%)',
        color: '#fff',
        borderRadius: 'var(--radius-sm)',
        fontWeight: 600,
        fontSize: '0.8rem',
        textDecoration: 'none',
        transition: 'all 0.15s',
        boxShadow: '0 2px 8px rgba(255, 94, 91, 0.3)',
        flexShrink: 0,
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.transform = 'translateY(-1px)'
        e.currentTarget.style.boxShadow = '0 4px 16px rgba(255, 94, 91, 0.45)'
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.transform = 'translateY(0)'
        e.currentTarget.style.boxShadow = '0 2px 8px rgba(255, 94, 91, 0.3)'
      }}
      title="Support on Ko-fi"
    >
      <Coffee size={15} />
      {!compact && <span>Support</span>}
    </a>
  )
}
