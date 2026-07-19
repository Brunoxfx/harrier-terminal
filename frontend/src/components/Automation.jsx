import { useCallback, useEffect, useState } from 'react'
import { Activity, Check, Copy, Download, Pencil, RefreshCw, Search } from 'lucide-react'
import { automationApi } from '../api/client'
import { useToast } from './Toast'

export function Automation() {
  const [urlText, setUrlText] = useState('')
  const [monitorUrl, setMonitorUrl] = useState('')
  const [interval, setInterval] = useState(60)
  const [tasks, setTasks] = useState([])
  const [albums, setAlbums] = useState([])
  const [monitors, setMonitors] = useState([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const { toast } = useToast()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [taskResponse, albumResponse, monitorResponse] = await Promise.all([
        automationApi.tasks(), automationApi.albums(query), automationApi.monitors(),
      ])
      setTasks(taskResponse.data)
      setAlbums(albumResponse.data)
      setMonitors(monitorResponse.data)
    } catch (err) {
      toast('Automation', err.response?.data?.detail || 'Could not load automation state', 'error')
    }
    setLoading(false)
  }, [query, toast])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  const enqueue = async () => {
    const urls = urlText.split(/\s+/).map((item) => item.trim()).filter(Boolean)
    if (!urls.length) return
    try {
      await automationApi.enqueue(urls)
      setUrlText('')
      toast('Download queued', `${urls.length} URL(s) added to the local queue`, 'success')
      load()
    } catch (err) {
      toast('Download failed', err.response?.data?.detail || 'Could not queue URLs', 'error')
    }
  }

  const createMonitor = async () => {
    if (!monitorUrl.trim()) return
    try {
      await automationApi.createMonitor(monitorUrl.trim(), Math.max(60, interval * 60))
      setMonitorUrl('')
      toast('Monitor active', 'Bunkr monitor saved', 'success')
      load()
    } catch (err) {
      toast('Monitor failed', err.response?.data?.detail || 'Could not create monitor', 'error')
    }
  }

  const rename = async (album) => {
    const name = window.prompt('New album name', album.album_name)
    if (!name?.trim()) return
    try {
      await automationApi.renameAlbum(album.id, name.trim())
      toast('Album renamed', 'The local folder was updated', 'success')
      load()
    } catch (err) {
      toast('Rename failed', err.response?.data?.detail || 'Could not rename album', 'error')
    }
  }

  const copyPath = async (path) => {
    if (!path) return
    await navigator.clipboard?.writeText(path)
    toast('Path copied', path, 'success')
  }

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: '1.35rem' }}>Automation</h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Download, organize and review locally before sending anything to Google Drive.</p>
        </div>
        <button className="btn btn-secondary" onClick={load} disabled={loading}><RefreshCw size={15} /> Refresh</button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1.3fr 1fr', gap: '1rem' }}>
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 650 }}><Download size={16} /> Queue URLs</div>
          <textarea value={urlText} onChange={(e) => setUrlText(e.target.value)} placeholder="One direct URL or Bunkr album per line" rows={4} />
          <button className="btn btn-primary" onClick={enqueue} disabled={!urlText.trim()}><Download size={15} /> Add to queue</button>
        </div>
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 650 }}><Activity size={16} /> Monitor Bunkr</div>
          <input value={monitorUrl} onChange={(e) => setMonitorUrl(e.target.value)} placeholder="https://bunkr.../a/..." />
          <div style={{ display: 'flex', gap: '0.5rem' }}><input type="number" min="1" value={interval} onChange={(e) => setInterval(parseInt(e.target.value) || 60)} /><span style={{ alignSelf: 'center', color: 'var(--text-muted)' }}>minutes</span></div>
          <button className="btn btn-primary" onClick={createMonitor} disabled={!monitorUrl.trim()}><Activity size={15} /> Save monitor</button>
        </div>
      </div>

      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.85rem' }}><Search size={16} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter albums" /></div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
          {albums.length === 0 ? <div style={{ color: 'var(--text-muted)' }}>No automation albums yet.</div> : albums.map((album) => (
            <div key={album.id} style={{ display: 'grid', gridTemplateColumns: '1.4fr 0.8fr 1.8fr auto', gap: '0.75rem', alignItems: 'center', padding: '0.75rem', background: 'var(--bg-elevated)', borderRadius: 'var(--radius)' }}>
              <div><div style={{ fontWeight: 600 }}>{album.album_name}</div><div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>{album.source_type} · {album.name_source}</div></div>
              <div><span className="badge">{album.completed_count}/{album.total_count}</span> <span className="badge">{album.status}</span></div>
              <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis' }}>{album.local_path || 'Waiting for download'}</div>
              <div style={{ display: 'flex', gap: '0.35rem' }}><button className="btn btn-ghost btn-sm" onClick={() => copyPath(album.local_path)} disabled={!album.local_path} title="Copy local path"><Copy size={13} /></button><button className="btn btn-ghost btn-sm" onClick={() => rename(album)} title="Rename album"><Pencil size={13} /></button>{album.review_required ? <span className="badge" style={{ color: 'var(--warning)' }}>Review</span> : <Check size={15} color="var(--success)" />}</div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
        <div className="card"><h2 style={{ fontSize: '0.95rem', marginBottom: '0.75rem' }}>Download queue</h2>{tasks.slice(0, 20).map((task) => <div key={task.id} style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem', padding: '0.45rem 0', borderBottom: '1px solid var(--border)', fontSize: '0.78rem' }}><span>#{task.id} {task.file_name || task.album_name}</span><span className="badge">{task.status}</span></div>)}</div>
        <div className="card"><h2 style={{ fontSize: '0.95rem', marginBottom: '0.75rem' }}>Monitors</h2>{monitors.map((monitor) => <div key={monitor.id} style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem', padding: '0.45rem 0', borderBottom: '1px solid var(--border)', fontSize: '0.78rem' }}><span>#{monitor.id} {monitor.url}</span><span className="badge">{monitor.active ? 'active' : 'paused'} · {monitor.new_count} new</span></div>)}</div>
      </div>
    </div>
  )
}
