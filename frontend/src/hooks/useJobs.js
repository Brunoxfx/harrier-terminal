import { useState, useEffect, useCallback } from 'react'
import { jobsApi } from '../api/client'

export function useJobs(wsEvents) {
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      const { data } = await jobsApi.list()
      setJobs(data)
    } catch (_) {}
    setLoading(false)
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    if (!wsEvents || wsEvents.length === 0) return
    const last = wsEvents[wsEvents.length - 1]
    if (last.type === 'job_update' && last.job_id) {
      setJobs((prev) =>
        prev.map((j) => (j.id === last.job_id ? { ...j, ...last.data } : j))
      )
    }
  }, [wsEvents])

  return { jobs, loading, refresh }
}
