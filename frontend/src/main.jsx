import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Icon } from './icons'
import { CameraPanel, Toggle } from './CameraPanel'
import { ResultPanel } from './ResultPanel'
import { request, runImageJob } from './api'
import './styles.css'
import './vision.css'

const navigation = [
  { id: 'live', label: 'Live inspection', icon: 'scan' },
  { id: 'upload', label: 'Image upload', icon: 'image' },
  { id: 'history', label: 'Inspection history', icon: 'history' },
]

function Sidebar({ page, navigate, health }) {
  return <aside className="sidebar">
    <div className="brand"><span className="brand-mark"><Icon name="scan" size={26}/></span>
      <span><strong>Product Inspector</strong><small>Vision workspace</small></span></div>
    <div className="nav-label">WORKSPACE</div>
    <nav aria-label="Workspace navigation">{navigation.map(item =>
      <button key={item.id} className={'nav-item ' + (page === item.id ? 'selected' : '')}
        aria-current={page === item.id ? 'page' : undefined} onClick={() => navigate(item.id)}>
        <Icon name={item.icon} size={20}/><span>{item.label}</span>{page === item.id && <i/>}
      </button>)}</nav>
    <div className="sidebar-bottom">
      <div className="model-card">
        <span className="model-icon"><Icon name="layers" size={20}/></span>
        <div><strong>{health?.engine || 'CLIP'}</strong><small><i className={'dot ' + (health ? 'online' : '')}/> {health?.model_status || 'Service offline'}</small></div>
      </div>
      <div className="sidebar-foot">Local inspection workspace</div>
    </div>
  </aside>
}

function InsightPanel({ recognition, auto, setAuto, voice, setVoice, busy }) {
  return <section className="card insight-card">
    <div className="card-heading">
      <div className="heading-icon"><Icon name="box"/></div>
      <div><h2>Product identification</h2><p>Latest visual result</p></div>
    </div>
    <div className={'identification ' + (recognition ? 'has-result' : '')}>
      {recognition ? <>
        <span className="insight-symbol"><Icon name="box" size={25}/></span>
        <span className="eyebrow">{recognition.user_confirmed ? 'CONFIRMED PRODUCT' : 'SUGGESTED PRODUCT'}</span>
        <h3>{recognition.product_name}</h3>
        <span className="category-tag">{recognition.category}</span>
        <p className="uncertainty">{recognition.uncertainty}</p>
      </> : <>
        <span className="insight-symbol"><Icon name="box" size={25}/></span>
        <h3>Waiting for a product</h3>
        <p>Start the camera or upload an image to see the identified product here.</p>
      </>}
    </div>
    <div className="detail-fields">
      <div><span>Category</span><strong>{recognition?.category || '—'}</strong></div>
      <div><span>Visible components</span><strong>{recognition?.visible_components?.join(', ') || '—'}</strong></div>
    </div>
    <div className="panel-divider"/>
    <div className="settings-label">RECOGNITION SETTINGS</div>
    <Toggle checked={auto} onChange={setAuto} icon="pulse" label="Automatic scanning" description="Send frames to the local AI"/>
    <Toggle checked={voice} onChange={setVoice} icon="volume" label="Spoken results" description="Read new product names aloud"/>
    {busy && <div className="processing"><span className="spinner"/> Processing image</div>}
  </section>
}

function UploadPanel({ onInspect, busy, online, onError, onReset }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [drag, setDrag] = useState(false)
  const input = useRef(null)
  const cameraInput = useRef(null)
  const canTakePhoto = window.matchMedia('(pointer: coarse)').matches
  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  function select(next) {
    if (!next || busy) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(next.type) || next.size > 20 * 1024 * 1024) {
      onError('Choose a JPEG, PNG or WEBP image under 20 MB.')
      return
    }
    onError('')
    onReset()
    setFile(next)
  }
  function selectFromPicker(event) {
    select(event.target.files[0])
    event.target.value = ''
  }
  return <section className="card camera-card">
    <div className="card-heading"><div className="heading-icon"><Icon name="image"/></div>
      <div><h2>Product image</h2><p>Choose a photo from your device</p></div></div>
    <div className={'upload-zone ' + (drag ? 'dragging' : '')}
      onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={e => { e.preventDefault(); setDrag(false); select(e.dataTransfer.files[0]) }}>
      {preview ? <img src={preview} alt="Selected product"/> : <>
        <span className="insight-symbol"><Icon name="upload" size={26}/></span>
        <strong>Drop a product image here</strong><span>JPEG, PNG or WEBP · up to 20 MB</span>
      </>}
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" hidden
        onChange={selectFromPicker}/>
      <button className="button secondary" disabled={busy} onClick={() => input.current?.click()}>{file ? 'Replace image' : 'Choose image'}</button>
      {canTakePhoto && <>
        <input ref={cameraInput} type="file" accept="image/*" capture="environment" hidden onChange={selectFromPicker}/>
        <button className="button secondary" disabled={busy} onClick={() => cameraInput.current?.click()}>
          <Icon name="camera" size={18}/> Take photo
        </button>
      </>}
    </div>
    <div className="camera-actions">
      <button className="button primary" disabled={!file || busy || !online} onClick={() => onInspect(file)}>
        <Icon name="scan" size={18}/> Run inspection
      </button>
      {file && <button className="button secondary" disabled={busy} onClick={() => { setFile(null); onReset() }}>Remove</button>}
    </div>
  </section>
}

function Workflow() {
  const steps = [
    ['camera', '01', 'Capture a view', 'Point the camera at a product or choose a photo.'],
    ['spark', '02', 'Identify & review', 'Review the product match and any signs of visible damage.'],
    ['file', '03', 'Get a report', 'Add a label photo for manufacturing details and download a PDF.'],
  ]
  return <section className="workflow">
    <div className="workflow-title"><h2>Inspection workflow</h2><span>How it works</span></div>
    <div className="steps">{steps.map(([icon, number, title, text]) =>
      <div className="step" key={number}><div className="step-icon"><Icon name={icon} size={20}/></div>
        <div><span className="step-number">{number}</span><h3>{title}</h3><p>{text}</p></div></div>)}</div>
  </section>
}

function HistoryPanel({ rows, selected, onSelect, error }) {
  return <section className="card history-card">
    <div className="card-heading"><div className="heading-icon"><Icon name="history"/></div>
      <div><h2>Saved inspections</h2><p>Open a previous visual assessment</p></div></div>
    {error ? <p className="error-inline">{error}</p> : !rows.length ? <div className="empty-history">
      <Icon name="history" size={26}/><strong>No inspections saved yet</strong><span>Run an inspection to create a report.</span>
    </div> : <div className="history-list">{rows.map(row =>
      <button key={row.id} className={'history-row ' + (selected === row.id ? 'active' : '')} onClick={() => onSelect(row.id)}>
        <span><strong>{row.product_name}</strong><small>{row.category} · {new Date(row.created_at).toLocaleString()}</small></span>
        <span className="category-tag">{row.condition || row.grade}</span><Icon name="arrow" size={17}/>
      </button>)}</div>}
  </section>
}

function App() {
  const [page, setPage] = useState('live')
  const [health, setHealth] = useState(null)
  const [recognition, setRecognition] = useState(null)
  const [profile, setProfile] = useState('')
  const [auto, setAuto] = useState(true)
  const [voice, setVoice] = useState(false)
  const [busy, setBusy] = useState(false)
  const [stage, setStage] = useState('')
  const [progress, setProgress] = useState(null)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const [record, setRecord] = useState(null)
  const [historyRecord, setHistoryRecord] = useState(null)
  const [rows, setRows] = useState([])
  const [historyError, setHistoryError] = useState('')
  const running = useRef(false)
  const controller = useRef(null)
  const spoken = useRef('')

  useEffect(() => {
    let active = true
    const check = () => request('/api/health').then(data => { if (active) setHealth(data) })
      .catch(() => { if (active) setHealth(null) })
    check()
    const timer = setInterval(check, 15000)
    return () => { active = false; clearInterval(timer); controller.current?.abort() }
  }, [])
  useEffect(() => {
    if (page !== 'history') return
    let active = true
    request('/api/inspections').then(data => { if (active) { setRows(data); setHistoryError('') } })
      .catch(err => { if (active) setHistoryError(err.message) })
    return () => { active = false }
  }, [page, record])
  useEffect(() => {
    if (!voice || !recognition || !('speechSynthesis' in window)) return
    const name = recognition.product_name
    if (name && name !== spoken.current) {
      spoken.current = name
      window.speechSynthesis.cancel()
      window.speechSynthesis.speak(new SpeechSynthesisUtterance(`Identified product: ${name}. Category: ${recognition.category}.`))
    }
    return () => window.speechSynthesis.cancel()
  }, [voice, recognition])

  const startJob = useCallback(async (blob, mode, revision = null) => {
    if (running.current) return null
    running.current = true
    setBusy(true); setError(''); setStage('Submitting image')
    const abort = new AbortController()
    controller.current = abort
    try {
      const result = await runImageJob(blob, mode, (message, job) => {
        setStage(message); setProgress(job.progress || null); setElapsed(job.elapsed_seconds || 0)
      }, abort.signal, mode === 'inspect' ? (revision?.profile ?? profile) : '', revision)
      if (mode === 'recognize') {
        setRecognition(result.recognition)
      } else {
        const saved = await request(`/api/inspections/${result.inspection_id}`, { signal: abort.signal })
        setRecord(saved)
        setRecognition(saved.result.recognition)
      }
      return result
    } catch (err) {
      if (err.name !== 'AbortError') setError(err.message || 'The inspection could not be completed.')
      return null
    } finally {
      running.current = false
      setBusy(false); setStage(''); setProgress(null); setElapsed(0)
    }
  }, [profile])
  const recognize = useCallback(blob => startJob(blob, 'recognize'), [startJob])
  const inspect = useCallback(blob => startJob(blob, 'inspect'), [startJob])

  async function confirmProduct(revision) {
    const job = await startJob(null, 'inspect', revision)
    if (job?.inspection_id && page === 'history') await openHistory(job.inspection_id)
  }

  function navigate(next) {
    setPage(next); setError(''); setHistoryRecord(null); setRecord(null); setRecognition(null)
  }
  async function openHistory(id) {
    setError('')
    try { setHistoryRecord(await request(`/api/inspections/${id}`)) }
    catch (err) { setError(err.message) }
  }
  const title = page === 'live' ? 'Live product inspection' : page === 'upload' ? 'Inspect an image' : 'Inspection history'
  const subtitle = page === 'live' ? 'Identify products in the camera view and capture a full visual assessment.'
    : page === 'upload' ? 'Analyze a saved product photograph and generate a visual report.'
    : 'Review previously saved assessments and download their reports.'
  return <div className="app-shell">
    <Sidebar page={page} navigate={navigate} health={health}/>
    <main className="main">
      <header className="topbar"><div className="breadcrumb"><Icon name="layers" size={17}/> Workspace <span>/</span> <b>{navigation.find(n => n.id === page)?.label}</b></div>
        <span className={'connection ' + (health ? 'connected' : '')}><i/> {health ? 'Service online' : 'Service offline'}</span>
      </header>
      <div className="content">
        <div className="page-intro"><div className="eyebrow"><span className="eyebrow-line"/> VISION WORKSPACE</div>
          <h1>{title}</h1><p>{subtitle}</p></div>
        {error && <div className="alert" role="alert">{error}<button onClick={() => setError('')} aria-label="Dismiss error">×</button></div>}
        {health?.shared && <p className="shared-workspace">Wi-Fi workspace · Your saved inspections are available in this browser session. Download any PDFs you want to keep.</p>}
        {health?.warning && <div className="hardware-warning" role="alert">
          <strong>Model setup needs attention</strong><span>{health.warning}</span>
          <small>See the Windows setup in the project README. Restart the backend after changing PyTorch.</small>
        </div>}
        {page !== 'history' && ['CLIP', 'Florence-2'].includes(health?.engine) && (!!health.profiles?.length || health.profile_error) && <div className="profile-panel">
          <label htmlFor="inspection-profile">Defect inspection profile</label>
          <select id="inspection-profile" value={profile} onChange={e => setProfile(e.target.value)} disabled={busy}>
            <option value="">Automatic matching</option>
            {(health.profiles || []).map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
          <small>{health.profile_error || (!health.profiles?.length
            ? 'No trained profiles installed. CLIP can flag possible visible damage without a profile.'
            : 'Select the matching product profile for YOLO and PatchCore checks.')}</small>
        </div>}
        {busy && <div className="job-status" role="status">
          <div className="job-status-line"><span className="spinner"/> <strong>{stage || 'Processing image'}</strong>
            <small>{Math.floor(elapsed / 60)}m {Math.floor(elapsed % 60)}s elapsed</small></div>
          {progress && <><progress value={progress.percent} max="100"/>
            <small>{(progress.downloaded_bytes / 1024 ** 3).toFixed(2)} / {(progress.total_bytes / 1024 ** 3).toFixed(2)} GiB cached · {progress.percent}%</small></>}
        </div>}
        {page !== 'history' ? <>
          <div className="workspace-grid">
            {page === 'live' ? <CameraPanel busy={busy} online={!!health && !health.blocked} onRecognize={recognize} onInspect={inspect}
              auto={auto} setAuto={setAuto} onError={setError}/> :
              <UploadPanel onReset={() => { setRecord(null); setRecognition(null) }} onInspect={inspect} busy={busy} online={!!health && !health.blocked} onError={setError}/>}
            <InsightPanel recognition={recognition} auto={auto} setAuto={setAuto} voice={voice} setVoice={setVoice} busy={busy}/>
          </div>
          {record ? <ResultPanel record={record} onConfirm={confirmProduct} busy={busy} health={health}/> : <Workflow/>}
        </> : <>
          <HistoryPanel rows={rows} selected={historyRecord?.id} onSelect={openHistory} error={historyError}/>
          <ResultPanel record={historyRecord} onConfirm={confirmProduct} busy={busy} health={health}/>
        </>}
        <footer className="page-footer"><Icon name="shield" size={15}/> Visual assessment only. Verify functionality and unseen surfaces separately.</footer>
      </div>
    </main>
  </div>
}

createRoot(document.getElementById('root')).render(<App/>)
