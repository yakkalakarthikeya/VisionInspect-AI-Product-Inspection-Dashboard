export async function request(path, options = {}) {
  const response = await fetch(path, options)
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* Keep the HTTP status if the response is not JSON. */ }
    throw new Error(detail)
  }
  return response.json()
}

export const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

export async function runImageJob(blob, mode, onStage, signal, profile = '', revision = null) {
  let submission
  if (revision) {
    let label = null
    if (revision.file) {
      label = await new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result)
        reader.onerror = () => reject(new Error('Could not open the label photo.'))
        reader.readAsDataURL(revision.file)
      })
    }
    submission = await request(`/api/inspections/${revision.id}/revise`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
      body: JSON.stringify({ product: revision.product, details: revision.changes, label, profile: profile || null }),
    })
  } else {
    const params = new URLSearchParams({ mode, ...(mode === 'inspect' && profile ? { profile } : {}) })
    submission = await request(`/api/jobs?${params}`, {
      method: 'POST', headers: { 'Content-Type': blob.type || 'image/jpeg' }, body: blob, signal,
    })
  }
  while (true) {
    const job = await request(`/api/jobs/${submission.job_id}`, { signal })
    onStage(job.stage, job)
    if (job.state === 'completed') return job.result
    if (job.state === 'failed') throw new Error(job.error || 'Inspection failed.')
    await delay(350)
  }
}
