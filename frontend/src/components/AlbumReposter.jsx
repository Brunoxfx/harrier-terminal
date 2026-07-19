import { useEffect, useMemo, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Archive, Check, Eye, Filter, Image, Loader2, Music, RefreshCw,
  Search, Send, X,
} from 'lucide-react'
import { format } from 'date-fns'
import { albumsApi, authApi } from '../api/client'
import { useJobs } from '../hooks/useJobs'
import { useToast } from './Toast'

function basename(path) {
  if (!path) return 'No file'
  return path.split(/[\\/]/).pop()
}

function shortCaption(caption) {
  if (!caption) return 'No caption'
  return caption.length > 220 ? `${caption.slice(0, 220)}...` : caption
}

export function AlbumReposter({ wsEvents }) {
  const { jobs } = useJobs()
  const { toast } = useToast()
  const [sessions, setSessions] = useState([])
  const [allJobs, setAllJobs] = useState(true)
  const [selectedJobs, setSelectedJobs] = useState([])
  const [artist, setArtist] = useState('')
  const [limit, setLimit] = useState(50)
  const [albums, setAlbums] = useState([])
  const [selectedAlbums, setSelectedAlbums] = useState([])
  const [loading, setLoading] = useState(false)
  const [previewAlbum, setPreviewAlbum] = useState(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [destination, setDestination] = useState('')
  const [sessionPhone, setSessionPhone] = useState('')
  const [skipDuplicates, setSkipDuplicates] = useState(true)
  const [scheduled, setScheduled] = useState(false)
  const [intervalSeconds, setIntervalSeconds] = useState(3600)
  const [repostProgress, setRepostProgress] = useState(null)
  const [activity, setActivity] = useState([])
  const processedEvents = useRef(0)

  useEffect(() => {
    authApi.getSessions().then(({ data }) => {
      setSessions(data)
      if (data.length && !sessionPhone) setSessionPhone(data[0].phone)
    }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!wsEvents) return
    const next = wsEvents.slice(processedEvents.current)
    processedEvents.current = wsEvents.length
    next.forEach((event) => {
      if (event.type !== 'repost_update') return
      setRepostProgress(event.data)
      const message = event.data.message || event.data.error || event.data.status
      setActivity((prev) => [{
        time: format(new Date(), 'HH:mm:ss'),
        message,
        status: event.data.status,
      }, ...prev].slice(0, 12))
    })
  }, [wsEvents])

  const groupedAlbums = useMemo(() => {
    return albums.reduce((acc, album) => {
      const key = album.album_name || 'Unsorted'
      acc[key] = acc[key] || []
      acc[key].push(album)
      return acc
    }, {})
  }, [albums])

  const loadAlbums = async () => {
    setLoading(true)
    try {
      const { data } = await albumsApi.aggregate({
        jobs: allJobs ? [] : selectedJobs,
        artist,
        limit,
      })
      setAlbums(data)
      setSelectedAlbums((prev) => prev.filter((id) => data.some((album) => album.id === id)))
    } catch (err) {
      toast('Could not load albums', err.response?.data?.detail || 'Album search failed', 'error')
    }
    setLoading(false)
  }

  useEffect(() => {
    loadAlbums()
  }, [])

  const toggleJob = (jobId) => {
    setAllJobs(false)
    setSelectedJobs((prev) => prev.includes(jobId)
      ? prev.filter((id) => id !== jobId)
      : [...prev, jobId])
  }

  const toggleAlbum = (albumId) => {
    setSelectedAlbums((prev) => prev.includes(albumId)
      ? prev.filter((id) => id !== albumId)
      : [...prev, albumId])
  }

  const selectVisible = () => {
    setSelectedAlbums((prev) => {
      const ids = new Set(prev)
      albums.forEach((album) => ids.add(album.id))
      return [...ids]
    })
  }

  const clearSelection = () => setSelectedAlbums([])

  const openPreview = async (albumId) => {
    setPreviewLoading(true)
    setPreviewAlbum(null)
    try {
      const { data } = await albumsApi.get(albumId)
      setPreviewAlbum(data)
    } catch (err) {
      toast('Preview failed', err.response?.data?.detail || 'Could not open album', 'error')
    }
    setPreviewLoading(false)
  }

  const repostSelected = async () => {
    if (!selectedAlbums.length || !destination.trim() || !sessionPhone) return
    try {
      await albumsApi.repost({
        selectedAlbums,
        destination: destination.trim(),
        sessionPhone,
        intervalSeconds: scheduled ? Math.max(0, parseInt(intervalSeconds) || 0) : 0,
        skipDuplicates,
      })
      toast('Repost queued', `${selectedAlbums.length} album(s) will be reposted`, 'success')
    } catch (err) {
      toast('Repost failed', err.response?.data?.detail || 'Could not queue repost', 'error')
    }
  }

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: '1.4rem', letterSpacing: '-0.03em', marginBottom: '0.2rem' }}>
            Album Reposter
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
            Curate intact Telegram albums across jobs and repost them as complete albums.
          </p>
        </div>
        <button className="btn btn-secondary" onClick={loadAlbums} disabled={loading}>
          {loading ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <RefreshCw size={15} />}
          Refresh
        </button>
      </div>

      <div className="card" style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: '1.25rem' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
            <Filter size={16} /> Source and artist filters
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            <input
              type="checkbox"
              checked={allJobs}
              onChange={(e) => {
                setAllJobs(e.target.checked)
                if (e.target.checked) setSelectedJobs([])
              }}
              style={{ width: 16 }}
            />
            Use all jobs
          </label>
          {!allJobs && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: '0.5rem', maxHeight: 170, overflow: 'auto' }}>
              {jobs.map((job) => (
                <label key={job.id} className="card" style={{ padding: '0.65rem', display: 'flex', gap: '0.5rem', alignItems: 'flex-start', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={selectedJobs.includes(job.id)}
                    onChange={() => toggleJob(job.id)}
                    style={{ width: 15, marginTop: 2 }}
                  />
                  <span className="truncate" style={{ fontSize: '0.8rem' }}>{job.channel_title || job.channel_target}</span>
                </label>
              ))}
            </div>
          )}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 120px', gap: '0.75rem' }}>
            <div className="form-group">
              <label className="label">Artist, hashtag, or album keyword</label>
              <div style={{ position: 'relative' }}>
                <Search size={14} style={{ position: 'absolute', left: 10, top: 11, color: 'var(--text-muted)' }} />
                <input value={artist} onChange={(e) => setArtist(e.target.value)} placeholder="RockBand, #album, #artistaX" style={{ paddingLeft: 32 }} />
              </div>
            </div>
            <div className="form-group">
              <label className="label">Limit</label>
              <input type="number" min="1" max="500" value={limit} onChange={(e) => setLimit(parseInt(e.target.value) || 50)} />
            </div>
          </div>
          <button className="btn btn-primary" onClick={loadAlbums} disabled={loading || (!allJobs && selectedJobs.length === 0)}>
            {loading ? <Loader2 size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <Search size={15} />}
            Find Albums
          </button>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', borderLeft: '1px solid var(--border)', paddingLeft: '1.25rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
            <Send size={16} /> Repost selected
          </div>
          <div className="form-group">
            <label className="label">Destination group/channel</label>
            <input value={destination} onChange={(e) => setDestination(e.target.value)} placeholder="@destination or t.me/destination" />
          </div>
          <div className="form-group">
            <label className="label">Posting session</label>
            <select value={sessionPhone} onChange={(e) => setSessionPhone(e.target.value)}>
              {sessions.map((session) => (
                <option key={session.phone} value={session.phone}>
                  {session.display_name || session.phone} ({session.phone})
                </option>
              ))}
            </select>
          </div>
          <label style={{ display: 'flex', gap: '0.55rem', alignItems: 'center', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
            <input type="checkbox" checked={skipDuplicates} onChange={(e) => setSkipDuplicates(e.target.checked)} style={{ width: 15 }} />
            Skip duplicates by content hash and caption
          </label>
          <label style={{ display: 'flex', gap: '0.55rem', alignItems: 'center', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
            <input type="checkbox" checked={scheduled} onChange={(e) => setScheduled(e.target.checked)} style={{ width: 15 }} />
            Schedule with interval
          </label>
          {scheduled && (
            <div className="form-group">
              <label className="label">Seconds between albums</label>
              <input type="number" min="0" value={intervalSeconds} onChange={(e) => setIntervalSeconds(parseInt(e.target.value) || 0)} />
            </div>
          )}
          <button className="btn btn-primary" onClick={repostSelected} disabled={!selectedAlbums.length || !destination.trim() || !sessionPhone}>
            <Send size={15} /> Repost {selectedAlbums.length || ''} Selected
          </button>
          {repostProgress && (
            <div style={{ padding: '0.75rem', borderRadius: 'var(--radius)', background: 'var(--bg-elevated)', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              <strong style={{ color: 'var(--text-primary)' }}>{repostProgress.status}</strong>
              {typeof repostProgress.posted === 'number' && (
                <span> - {repostProgress.posted} posted, {repostProgress.skipped || 0} skipped, {repostProgress.failed || 0} failed</span>
              )}
            </div>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
        <span className="badge badge-completed"><Archive size={10} /> {albums.length} albums</span>
        <span className="badge badge-running"><Check size={10} /> {selectedAlbums.length} selected</span>
        <button className="btn btn-secondary btn-sm" onClick={selectVisible} disabled={!albums.length}>Select visible</button>
        <button className="btn btn-ghost btn-sm" onClick={clearSelection} disabled={!selectedAlbums.length}>Clear</button>
      </div>

      {loading ? (
        <div className="skeleton" style={{ height: 240, borderRadius: 'var(--radius-lg)' }} />
      ) : albums.length === 0 ? (
        <div style={{ padding: '4rem 2rem', textAlign: 'center', border: '1px dashed var(--border)', borderRadius: 'var(--radius-lg)', color: 'var(--text-muted)' }}>
          <div style={{ fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.4rem' }}>
            No albums found yet
          </div>
          <div style={{ maxWidth: 560, margin: '0 auto', fontSize: '0.875rem' }}>
            Albums only appear for jobs scraped after this feature was added, because Harrier now stores Telegram's grouped album id during download. Continue or restart a job that contains grouped media, then refresh this page.
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {Object.entries(groupedAlbums).map(([group, items]) => (
            <section key={group} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              <h2 style={{ fontSize: '0.92rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
                <Music size={14} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} /> {group}
              </h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '1rem' }}>
                {items.map((album) => (
                  <AlbumCard
                    key={album.id}
                    album={album}
                    selected={selectedAlbums.includes(album.id)}
                    onToggle={() => toggleAlbum(album.id)}
                    onPreview={() => openPreview(album.id)}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {activity.length > 0 && (
        <div className="card" style={{ padding: '1rem' }}>
          <div style={{ fontWeight: 600, marginBottom: '0.75rem', color: 'var(--text-secondary)' }}>Repost activity</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
            {activity.map((item, index) => (
              <div key={`${item.time}-${index}`} style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                <span className="mono text-muted">{item.time}</span> {item.message}
              </div>
            ))}
          </div>
        </div>
      )}

      <AlbumPreview
        album={previewAlbum}
        loading={previewLoading}
        onClose={() => setPreviewAlbum(null)}
      />
    </div>
  )
}

function AlbumCard({ album, selected, onToggle, onPreview }) {
  return (
    <motion.div layout className="card" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
      <div style={{ display: 'flex', gap: '0.75rem' }}>
        <button onClick={onToggle} style={{
          width: 26,
          height: 26,
          borderRadius: '50%',
          flexShrink: 0,
          background: selected ? 'var(--accent)' : 'var(--bg-elevated)',
          color: '#fff',
          border: '1px solid var(--border)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}>
          {selected ? <Check size={14} /> : null}
        </button>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="truncate" style={{ fontWeight: 650 }}>{album.album_name || 'Untitled album'}</div>
          <div className="truncate" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{album.channel_title || album.channel_target}</div>
        </div>
      </div>

      <div style={{
        height: 78,
        borderRadius: 'var(--radius)',
        background: 'linear-gradient(135deg, var(--bg-elevated), var(--bg-hover))',
        border: '1px solid var(--border)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        color: 'var(--text-muted)',
        flexDirection: 'column',
        gap: '0.25rem',
      }}>
        <Image size={22} />
        <span style={{ fontSize: '0.72rem' }}>{basename(album.first_media_path)}</span>
      </div>

      <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', minHeight: 66 }}>
        {shortCaption(album.caption)}
      </p>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
        <span className="badge" style={{ background: 'var(--cyan-muted)', color: 'var(--cyan)' }}>
          {album.media_count || 0} media
        </span>
        {album.last_reposted_at && (
          <span className="badge badge-paused">Reposted</span>
        )}
        {album.source_date && (
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
            {format(new Date(album.source_date), 'MMM d, yyyy')}
          </span>
        )}
        <button className="btn btn-ghost btn-sm" onClick={onPreview} style={{ marginLeft: 'auto' }}>
          <Eye size={13} /> Preview
        </button>
      </div>
    </motion.div>
  )
}

function AlbumPreview({ album, loading, onClose }) {
  return (
    <AnimatePresence>
      {(album || loading) && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 600, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
            style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.68)', backdropFilter: 'blur(4px)' }} />
          <motion.div initial={{ opacity: 0, scale: 0.96, y: 12 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.96, y: 12 }}
            className="card" style={{ position: 'relative', width: '100%', maxWidth: 760, maxHeight: '86vh', overflow: 'auto' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', marginBottom: '1rem' }}>
              <div>
                <h2 style={{ fontSize: '1.05rem', fontWeight: 700 }}>Album preview</h2>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Albums are reposted as a single intact batch.</p>
              </div>
              <button className="btn btn-ghost btn-icon" onClick={onClose}><X size={18} /></button>
            </div>
            {loading ? (
              <div className="skeleton" style={{ height: 180 }} />
            ) : album ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div>
                  <div style={{ fontWeight: 650 }}>{album.album_name || 'Untitled album'}</div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{album.channel_title || album.channel_target}</div>
                </div>
                <div style={{ padding: '0.85rem', background: 'var(--bg-elevated)', borderRadius: 'var(--radius)', whiteSpace: 'pre-wrap', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                  {album.caption || 'No caption'}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '0.75rem' }}>
                  {(album.media || []).map((media, index) => (
                    <div key={media.id} style={{ padding: '0.75rem', background: 'var(--bg-elevated)', borderRadius: 'var(--radius)', border: '1px solid var(--border)' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: 'var(--text-secondary)', fontSize: '0.78rem', marginBottom: '0.4rem' }}>
                        <Image size={13} /> #{index + 1} {media.file_type || 'media'}
                      </div>
                      <div className="truncate" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{media.file_name || basename(media.file_path)}</div>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}
