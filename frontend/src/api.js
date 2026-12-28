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

export async function runImageJob(blob, mode, onStage, signal, profile = '') {
  const { job_id } = await request(`/api/jobs?${new URLSearchParams({ mode, ...(mode === 'inspect' && profile ? { profile } : {}) })}`, {
    method: 'POST', headers: { 'Content-Type': blob.type || 'image/jpeg' }, body: blob, signal,
  })
  while (true) {
    const job = await request(`/api/jobs/${job_id}`, { signal })
    onStage(job.stage, job)
    if (job.state === 'completed') return job.result
    if (job.state === 'failed') throw new Error(job.error || 'Inspection failed.')
    await delay(1500)
  }
}
