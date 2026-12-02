const BASE = import.meta.env.VITE_API_URL || ''

async function j(path, opts) {
  const r = await fetch(BASE + path, opts)
  if (!r.ok) {
    let msg = r.statusText
    try { const b = await r.json(); msg = typeof b.detail === 'string' ? b.detail : JSON.stringify(b.detail) } catch { /* ignore */ }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  stats: () => j('/api/stats'),
  list: () => j('/api/investigations'),
  get: (id) => j(`/api/investigations/${id}`),
  events: (id, after = 0) => j(`/api/investigations/${id}/events?after=${after}`),
  scenarios: () => j('/api/scenarios'),
  create: (body) => j('/api/investigations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  reportUrl: (id, fmt) => `${BASE}/api/investigations/${id}/report?format=${fmt}`,
}
