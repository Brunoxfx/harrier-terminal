import { useState, useCallback, useRef } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { Navbar } from './components/Navbar'
import { Dashboard } from './components/Dashboard'
import { JobsPage } from './components/JobsPage'
import { JobDetail } from './components/JobDetail'
import { DataPage } from './components/DataPage'
import { AlbumReposter } from './components/AlbumReposter'
import { LookupPage } from './components/LookupPage'
import { Automation } from './components/Automation'
import { Settings } from './components/Settings'
import { ToastContainer, useToast } from './components/Toast'
import { useWebSocket } from './hooks/useWebSocket'

function AppInner() {
  const [wsConnected, setWsConnected] = useState(false)
  const [wsEvents, setWsEvents] = useState([])
  const { toast } = useToast()
  const wsRef = useRef(null)

  const handleWsMessage = useCallback((event) => {
    setWsConnected(true)
    if (event.type === 'notification') {
      toast(event.data.title, event.data.body, event.data.variant)
      return
    }
    setWsEvents((prev) => [...prev.slice(-199), event])
  }, [toast])

  useWebSocket(handleWsMessage)

  return (
    <BrowserRouter>
      <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh' }}>
        <Navbar wsConnected={wsConnected} />
        <main style={{ flex: 1 }}>
          <Routes>
            <Route path="/" element={<Dashboard wsEvents={wsEvents} />} />
            <Route path="/jobs" element={<JobsPage wsEvents={wsEvents} />} />
            <Route path="/jobs/:id" element={<JobDetail wsEvents={wsEvents} />} />
            <Route path="/data" element={<DataPage />} />
            <Route path="/album-reposter" element={<AlbumReposter wsEvents={wsEvents} />} />
            <Route path="/lookup" element={<LookupPage />} />
            <Route path="/automation" element={<Automation />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      <ToastContainer />
    </BrowserRouter>
  )
}

export default function App() {
  return <AppInner />
}
