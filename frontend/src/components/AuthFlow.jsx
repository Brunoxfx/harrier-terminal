import { useState, useEffect, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Phone, KeyRound, QrCode, CheckCircle, Loader2, Lock, ChevronLeft } from 'lucide-react'
import { authApi } from '../api/client'
import { useToast } from './Toast'

const tabs = [
  { id: 'phone', label: 'Phone', icon: <Phone size={14} /> },
  { id: 'qr', label: 'QR Code', icon: <QrCode size={14} /> },
]

export function AuthFlow({ onSuccess }) {
  const [tab, setTab] = useState('phone')
  const [step, setStep] = useState('phone')
  const [phone, setPhone] = useState('')
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [needs2fa, setNeeds2fa] = useState(false)
  const [loading, setLoading] = useState(false)
  const [qrData, setQrData] = useState(null)
  const qrSessionId = useRef(`qr-${Date.now()}`)
  const pollRef = useRef(null)
  const refreshRef = useRef(null)
  const { toast } = useToast()

  useEffect(() => {
    return () => {
      clearInterval(pollRef.current)
      clearTimeout(refreshRef.current)
    }
  }, [])

  const requestCode = async (e) => {
    e.preventDefault()
    if (!phone.trim()) return
    setLoading(true)
    try {
      await authApi.requestCode(phone.trim())
      setStep('code')
      toast('Code sent', 'Check your Telegram app for the login code', 'success')
    } catch (err) {
      toast('Failed', err.response?.data?.detail || 'Could not send code', 'error')
    }
    setLoading(false)
  }

  const verifyCode = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const result = await authApi.verifyCode(phone, code, needs2fa ? password : undefined)
      toast('Authenticated', `Welcome, ${result.data.display_name}`, 'success')
      onSuccess(result.data)
    } catch (err) {
      const msg = err.response?.data?.detail || ''
      if (msg.toLowerCase().includes('password')) {
        setNeeds2fa(true)
        toast('2FA Required', 'Enter your two-factor authentication password', 'warning')
      } else {
        toast('Failed', msg || 'Invalid code', 'error')
      }
    }
    setLoading(false)
  }

  const stopQr = () => {
    clearInterval(pollRef.current)
    clearTimeout(refreshRef.current)
  }

  const loadQr = async () => {
    stopQr()
    setLoading(true)
    try {
      const { data } = await authApi.getQr(qrSessionId.current)
      setQrData(data.qr)

      pollRef.current = setInterval(async () => {
        try {
          const { data: poll } = await authApi.pollQr(qrSessionId.current)
          if (poll.authenticated) {
            stopQr()
            toast('Authenticated', `Welcome, ${poll.user?.display_name}`, 'success')
            onSuccess(poll.user)
          } else if (poll.needs_2fa) {
            stopQr()
            toast('2FA Required', 'Use phone login to enter your two-factor password', 'warning')
            setTab('phone')
            setStep('code')
          }
        } catch (_) {}
      }, 3500)

      refreshRef.current = setTimeout(() => {
        loadQr()
      }, 25000)

    } catch (err) {
      toast('QR Error', err.response?.data?.detail || 'Failed to generate QR', 'error')
    }
    setLoading(false)
  }

  useEffect(() => {
    if (tab === 'qr') {
      loadQr()
    } else {
      stopQr()
      setQrData(null)
      setStep('phone')
    }
    return stopQr
  }, [tab])

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '2rem',
      background: 'radial-gradient(ellipse at 50% 0%, rgba(79,70,229,0.08) 0%, transparent 70%)',
    }}>
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        style={{ width: '100%', maxWidth: 420 }}
      >
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <div style={{
            width: 52,
            height: 52,
            background: 'linear-gradient(135deg, var(--accent) 0%, var(--cyan) 100%)',
            borderRadius: 14,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            margin: '0 auto 1rem',
            boxShadow: '0 0 32px var(--accent-glow)',
          }}>
            <Lock size={24} color="#fff" strokeWidth={2} />
          </div>
          <h1 style={{ fontSize: '1.5rem', fontWeight: 700, letterSpacing: '-0.03em', marginBottom: '0.35rem' }}>
            Connect to Telegram
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
            Authenticate to start scraping
          </p>
        </div>

        <div className="card" style={{ padding: '1.75rem' }}>
          <div style={{
            display: 'flex',
            background: 'var(--bg-elevated)',
            borderRadius: 'var(--radius-sm)',
            padding: 3,
            marginBottom: '1.5rem',
            gap: 3,
          }}>
            {tabs.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                style={{
                  flex: 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '0.4rem',
                  padding: '0.45rem',
                  borderRadius: 5,
                  fontSize: '0.82rem',
                  fontWeight: 500,
                  background: tab === t.id ? 'var(--bg-card)' : 'transparent',
                  color: tab === t.id ? 'var(--text-primary)' : 'var(--text-muted)',
                  border: tab === t.id ? '1px solid var(--border)' : '1px solid transparent',
                  cursor: 'pointer',
                  transition: 'all 0.15s',
                }}
              >
                {t.icon} {t.label}
              </button>
            ))}
          </div>

          <AnimatePresence mode="wait">
            {tab === 'phone' ? (
              <motion.div key="phone-tab" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
                {step === 'phone' ? (
                  <form onSubmit={requestCode} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <div className="form-group">
                      <label className="label">Phone number</label>
                      <input
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+1 555 000 0000"
                        type="tel"
                        autoFocus
                        required
                      />
                    </div>
                    <button className="btn btn-primary" type="submit" disabled={loading} style={{ width: '100%', justifyContent: 'center' }}>
                      {loading ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <Phone size={15} />}
                      {loading ? 'Sending...' : 'Send Code'}
                    </button>
                  </form>
                ) : (
                  <form onSubmit={verifyCode} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => { setStep('phone'); setCode(''); setPassword(''); setNeeds2fa(false) }}
                      style={{ alignSelf: 'flex-start', marginBottom: '-0.25rem' }}
                    >
                      <ChevronLeft size={14} /> {phone}
                    </button>
                    <div className="form-group">
                      <label className="label">Verification code</label>
                      <input
                        value={code}
                        onChange={(e) => setCode(e.target.value)}
                        placeholder="12345"
                        autoFocus
                        required
                        maxLength={8}
                        style={{ fontFamily: 'var(--font-mono)', letterSpacing: '0.15em', fontSize: '1.1rem', textAlign: 'center' }}
                      />
                    </div>
                    {needs2fa && (
                      <div className="form-group">
                        <label className="label">2FA Password</label>
                        <input
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          type="password"
                          placeholder="Your two-factor password"
                          autoFocus
                          required
                        />
                      </div>
                    )}
                    <button className="btn btn-primary" type="submit" disabled={loading} style={{ width: '100%', justifyContent: 'center' }}>
                      {loading ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <CheckCircle size={15} />}
                      {loading ? 'Verifying...' : 'Verify'}
                    </button>
                  </form>
                )}
              </motion.div>
            ) : (
              <motion.div key="qr-tab" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                style={{ textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '1rem' }}>
                {loading ? (
                  <div style={{ padding: '2rem' }}>
                    <Loader2 size={32} style={{ animation: 'spin 0.8s linear infinite', color: 'var(--text-muted)' }} />
                  </div>
                ) : qrData ? (
                  <>
                    <img src={qrData} alt="QR Code" style={{
                      width: 200,
                      height: 200,
                      borderRadius: 'var(--radius)',
                      border: '2px solid var(--border)',
                    }} />
                    <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', maxWidth: 280 }}>
                      Open Telegram → Settings → Devices → Link Desktop Device, then scan this code
                    </p>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: 'var(--text-muted)', fontSize: '0.78rem' }}>
                      <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--success)', animation: 'pulse-dot 1.5s infinite' }} />
                      Waiting for scan...
                    </div>
                  </>
                ) : (
                  <button className="btn btn-secondary" onClick={loadQr}>Generate QR Code</button>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </motion.div>
    </div>
  )
}
