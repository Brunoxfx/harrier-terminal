import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  Save, Loader2, Plus, Trash2, LogOut, User,
  Key, FolderOpen, Webhook, Bell, HardDrive,
} from 'lucide-react'
import { settingsApi, authApi } from '../api/client'
import { useToast } from './Toast'
import { AuthFlow } from './AuthFlow'

export function Settings() {
  const [settings, setFormSettings] = useState({
    api_id: '',
    api_hash: '',
    download_dir: '',
    download_dirs: [''],
    webhook_url: '',
    webhook_keywords: '',
  })
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [showAuth, setShowAuth] = useState(false)
  const { toast } = useToast()

  const load = async () => {
    setLoading(true)
    try {
      const [{ data: s }, { data: sess }] = await Promise.all([
        settingsApi.get(),
        authApi.getSessions(),
      ])
      setFormSettings({
        api_id: s.api_id || '',
        api_hash: s.api_hash || '',
        download_dir: s.download_dir || '',
        download_dirs: (s.download_dirs && s.download_dirs.length ? s.download_dirs : [s.download_dir || '']),
        webhook_url: s.webhook_url || '',
        webhook_keywords: s.webhook_keywords || '',
      })
      setSessions(sess)
    } catch (_) {}
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const downloadDirs = (settings.download_dirs || [])
        .map((dir) => dir.trim())
        .filter(Boolean)
      await settingsApi.update({
        api_id: settings.api_id ? parseInt(settings.api_id) : undefined,
        api_hash: settings.api_hash || undefined,
        download_dir: downloadDirs[0] || settings.download_dir || undefined,
        download_dirs: downloadDirs,
        webhook_url: settings.webhook_url,
        webhook_keywords: settings.webhook_keywords,
      })
      toast('Settings saved', 'Configuration updated successfully', 'success')
    } catch (err) {
      toast('Failed', err.response?.data?.detail || 'Could not save settings', 'error')
    }
    setSaving(false)
  }

  const handleLogout = async (phone) => {
    if (!confirm(`Remove session for ${phone}?`)) return
    try {
      await authApi.logout(phone)
      setSessions((prev) => prev.filter((s) => s.phone !== phone))
      toast('Session removed', phone, 'info')
    } catch (err) {
      toast('Failed', err.response?.data?.detail || 'Could not remove session', 'error')
    }
  }

  const updateDownloadDir = (index, value) => {
    setFormSettings((prev) => {
      const nextDirs = [...(prev.download_dirs || [''])]
      nextDirs[index] = value
      return {
        ...prev,
        download_dir: index === 0 ? value : prev.download_dir,
        download_dirs: nextDirs,
      }
    })
  }

  const addDownloadDir = () => {
    setFormSettings((prev) => ({
      ...prev,
      download_dirs: [...(prev.download_dirs || ['']), ''],
    }))
  }

  const removeDownloadDir = (index) => {
    setFormSettings((prev) => {
      const nextDirs = (prev.download_dirs || ['']).filter((_, i) => i !== index)
      const normalizedDirs = nextDirs.length ? nextDirs : ['']
      return {
        ...prev,
        download_dir: normalizedDirs[0] || '',
        download_dirs: normalizedDirs,
      }
    })
  }

  if (showAuth) {
    return (
      <div>
        <button
          className="btn btn-ghost btn-sm"
          onClick={() => setShowAuth(false)}
          style={{ margin: '1rem 1.5rem' }}
        >
          ← Back to Settings
        </button>
        <AuthFlow onSuccess={() => { setShowAuth(false); load() }} />
      </div>
    )
  }

  return (
    <div style={{ maxWidth: 720, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      <div>
        <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.25rem' }}>Settings</h1>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>Configure Harrier and manage your Telegram sessions</p>
      </div>

      <Section icon={<Key size={16} />} title="Telegram API Credentials">
        <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginBottom: '1rem' }}>
          Get your API ID and hash from{' '}
          <a href="https://my.telegram.org/apps" target="_blank" rel="noopener noreferrer">my.telegram.org/apps</a>
        </p>
        <form onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: '0.75rem' }}>
            <div className="form-group">
              <label className="label">API ID</label>
              <input
                value={settings.api_id}
                onChange={(e) => setFormSettings((p) => ({ ...p, api_id: e.target.value }))}
                placeholder="12345678"
                type="number"
              />
            </div>
            <div className="form-group">
              <label className="label">API Hash</label>
              <input
                value={settings.api_hash}
                onChange={(e) => setFormSettings((p) => ({ ...p, api_hash: e.target.value }))}
                placeholder="0123456789abcdef0123456789abcdef"
                type="password"
              />
            </div>
          </div>

          <div className="form-group">
            <label className="label"><FolderOpen size={13} style={{ display: 'inline', marginRight: 4 }} />Storage Locations</label>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              {(settings.download_dirs || ['']).map((dir, index) => (
                <div key={index} style={{ display: 'grid', gridTemplateColumns: 'auto minmax(0, 1fr) auto', gap: '0.55rem', alignItems: 'center' }}>
                  <span
                    className="badge"
                    style={{
                      background: index === 0 ? 'var(--accent-muted)' : 'var(--bg-elevated)',
                      color: index === 0 ? 'var(--text-accent)' : 'var(--text-secondary)',
                      border: '1px solid var(--border)',
                    }}
                  >
                    <HardDrive size={12} /> {index + 1}
                  </span>
                  <input
                    value={dir}
                    onChange={(e) => updateDownloadDir(index, e.target.value)}
                    placeholder={index === 0 ? 'D:\\Harrier' : 'E:\\Harrier'}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost btn-icon"
                    onClick={() => removeDownloadDir(index)}
                    title="Remove storage location"
                    aria-label="Remove storage location"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={addDownloadDir} style={{ alignSelf: 'flex-start', marginTop: '0.15rem' }}>
              <Plus size={14} /> Add Storage
            </button>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              Harrier uses the first location, then moves to the next one when a drive is full.
            </div>
          </div>

          <hr className="divider" />

          <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <Webhook size={13} /> Webhook / Alerting
          </div>

          <div className="form-group">
            <label className="label">Webhook URL (Discord / Slack / Custom)</label>
            <input
              value={settings.webhook_url}
              onChange={(e) => setFormSettings((p) => ({ ...p, webhook_url: e.target.value }))}
              placeholder="https://discord.com/api/webhooks/..."
            />
          </div>

          <div className="form-group">
            <label className="label"><Bell size={13} style={{ display: 'inline', marginRight: 4 }} />Alert Keywords (comma-separated)</label>
            <input
              value={settings.webhook_keywords}
              onChange={(e) => setFormSettings((p) => ({ ...p, webhook_keywords: e.target.value }))}
              placeholder="bitcoin, password, admin, secret"
            />
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              Webhook fires when any scraped message contains one of these words
            </div>
          </div>

          <button className="btn btn-primary" type="submit" disabled={saving} style={{ alignSelf: 'flex-start' }}>
            {saving ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <Save size={15} />}
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
        </form>
      </Section>

      <Section icon={<User size={16} />} title="Telegram Sessions">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', marginBottom: '1rem' }}>
          {sessions.length === 0 ? (
            <div style={{ fontSize: '0.875rem', color: 'var(--text-muted)', padding: '0.5rem 0' }}>
              No sessions. Add one to start scraping.
            </div>
          ) : sessions.map((s) => (
            <motion.div
              key={s.phone}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              style={{
                display: 'flex', alignItems: 'center', gap: '0.75rem',
                padding: '0.75rem 1rem',
                background: 'var(--bg-elevated)',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border)',
              }}
            >
              <div style={{
                width: 36, height: 36, borderRadius: '50%',
                background: 'var(--accent-muted)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: 'var(--text-accent)', fontSize: '0.9rem', fontWeight: 600, flexShrink: 0,
              }}>
                {(s.display_name || s.phone)[0].toUpperCase()}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{s.display_name || s.phone}</div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  {s.username ? `@${s.username} · ` : ''}{s.phone}
                </div>
              </div>
              <button className="btn btn-danger btn-sm" onClick={() => handleLogout(s.phone)}>
                <LogOut size={13} /> Remove
              </button>
            </motion.div>
          ))}
        </div>
        <button className="btn btn-secondary btn-sm" onClick={() => setShowAuth(true)}>
          <Plus size={14} /> Add Account
        </button>
      </Section>
    </div>
  )
}

function Section({ icon, title, children }) {
  return (
    <div className="card" style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontWeight: 600, fontSize: '1rem' }}>
        <span style={{ color: 'var(--text-accent)' }}>{icon}</span>
        {title}
      </div>
      <hr className="divider" />
      {children}
    </div>
  )
}
