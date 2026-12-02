import { useEffect, useRef, useState } from 'react'
import { api } from '../api'

// Polls the backend event log (real events persisted by the agent) until the investigation finishes.
export function useInvestigation(id) {
  const [events, setEvents] = useState([])
  const [status, setStatus] = useState('queued')
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState(null)
  const last = useRef(0)

  useEffect(() => {
    let stop = false
    let timer
    setEvents([])
    setStatus('queued')
    setDetail(null)
    setError(null)
    last.current = 0

    api.get(id).then((d) => { if (!stop) setDetail(d) }).catch(() => { /* handled by event poll */ })

    const tick = async () => {
      try {
        const r = await api.events(id, last.current)
        if (stop) return
        if (r.events.length) {
          last.current = r.events[r.events.length - 1].id
          setEvents((e) => [...e, ...r.events])
        }
        setStatus(r.status)
        setError(null)
        if (r.status === 'queued' || r.status === 'running') {
          timer = setTimeout(tick, 800)
        } else {
          const full = await api.get(id)
          if (!stop) setDetail(full)
        }
      } catch (e) {
        if (!stop) {
          setError(e.message)
          timer = setTimeout(tick, 2500)
        }
      }
    }
    tick()
    return () => {
      stop = true
      clearTimeout(timer)
    }
  }, [id])

  return { events, status, detail, error }
}
