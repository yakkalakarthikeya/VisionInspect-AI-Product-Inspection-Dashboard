import { useCallback, useEffect, useRef, useState } from 'react'
import { Icon } from './icons'

export function Toggle({ checked, onChange, label, description, icon }) {
  return <label className="toggle-row">
    <span className="toggle-icon"><Icon name={icon} size={18}/></span>
    <span className="toggle-copy"><strong>{label}</strong><small>{description}</small></span>
    <input type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)}/>
    <span className="switch" aria-hidden="true"/>
  </label>
}

function CameraPlaceholder() {
  return <div className="camera-placeholder">
    <div className="viewfinder">
      <i className="corner tl"/><i className="corner tr"/><i className="corner bl"/><i className="corner br"/>
      <span className="camera-symbol"><Icon name="camera" size={34}/></span>
    </div>
    <strong>Camera is off</strong>
    <span>Start your camera to identify a product in view.</span>
  </div>
}

export function CameraPanel({ busy, online, onRecognize, onInspect, auto, setAuto, onError }) {
  const video = useRef(null)
  const media = useRef(null)
  const mounted = useRef(true)
  const lastScan = useRef(0)
  const [stream, setStream] = useState(null)
  const [ready, setReady] = useState(false)
  const [starting, setStarting] = useState(false)
  const [angles, setAngles] = useState([])
  const picker = useRef(null)
  const liveAvailable = !!navigator.mediaDevices?.getUserMedia

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      media.current?.getTracks().forEach(track => track.stop())
      media.current = null
    }
  }, [])
  useEffect(() => {
    if (video.current && stream) {
      video.current.srcObject = stream
      video.current.play().catch(() => {})
    }
  }, [stream])

  async function startCamera() {
    onError('')
    if (!navigator.mediaDevices?.getUserMedia) {
      onError('Camera access requires localhost or a secure HTTPS connection.')
      return
    }
    setStarting(true)
    try {
      const next = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      })
      if (!mounted.current) { next.getTracks().forEach(track => track.stop()); return }
      media.current = next
      lastScan.current = 0
      setStream(next)
    } catch (error) {
      onError(error.name === 'NotAllowedError' ? 'Camera permission was denied. Allow access in your browser settings.'
        : 'Could not start the camera. Check that a camera is connected and available.')
    } finally {
      if (mounted.current) setStarting(false)
    }
  }
  function stopCamera() {
    media.current?.getTracks().forEach(track => track.stop())
    media.current = null
    setStream(null)
    setReady(false)
  }
  const capture = useCallback(() => new Promise((resolve, reject) => {
    const current = video.current
    if (!current?.videoWidth || !current.videoHeight) { reject(new Error('Camera frame is not ready.')); return }
    const scale = Math.min(1, 1600 / Math.max(current.videoWidth, current.videoHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(current.videoWidth * scale)
    canvas.height = Math.round(current.videoHeight * scale)
    canvas.getContext('2d').drawImage(current, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('Could not capture the frame.')), 'image/jpeg', 0.92)
  }), [])

  useEffect(() => {
    if (!stream || !ready || !auto || busy || !online || angles.length) return
    const timer = setTimeout(async () => {
      try {
        const blob = await capture()
        const result = await onRecognize(blob)
        lastScan.current = Date.now()
        if (!result && mounted.current) setAuto(false)
      } catch (error) {
        onError(error.message)
        setAuto(false)
      }
    }, lastScan.current ? Math.max(500, 15000 - (Date.now() - lastScan.current)) : 500)
    return () => clearTimeout(timer)
  }, [stream, ready, auto, busy, online, angles.length, capture, onRecognize, onError, setAuto])

  async function inspectFrame() {
    try { await onInspect(await capture()) } catch (error) { onError(error.message) }
  }
  function addAngle(photo) {
    if (!photo) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(photo.type)) {
      onError('Choose a JPEG, PNG or WEBP photo.')
      return
    }
    if (angles.reduce((size, angle) => size + angle.size, photo.size) > 20 * 1024 ** 2) {
      onError('Use up to 20 MB of photos combined.')
      return
    }
    onError('')
    setAngles(previous => previous.length < 4 ? [...previous, photo] : previous)
  }
  async function captureAngle() {
    try { addAngle(await capture()) } catch (error) { onError(error.message) }
  }
  return <section className="card camera-card">
    <div className="card-heading">
      <div className="heading-icon"><Icon name="camera"/></div>
      <div><h2>Camera inspection</h2><p>Start with a full view. Add up to four angles of the same product.</p></div>
      <span className={'feed-state ' + (stream ? 'live' : '')}><i/>{stream ? 'Live' : 'Standby'}</span>
    </div>
    {liveAvailable && <div className={'viewport ' + (stream ? 'viewport-live' : '')}>
      {stream ? <video ref={video} muted playsInline onLoadedData={() => setReady(true)}/> : <CameraPlaceholder/>}
      {stream && <span className="video-badge"><i/> CAMERA ACTIVE</span>}
    </div>}
    {!liveAvailable && <p className="action-hint">Use your device’s camera to take a photo at each angle. Streaming preview requires HTTPS or localhost.</p>}
    <div className="camera-actions">
      {stream ? <>
        <button className="button secondary" onClick={stopCamera}><Icon name="stop" size={17}/> Stop camera</button>
        <button className="button secondary" onClick={captureAngle} disabled={!ready || busy || angles.length >= 4}>Capture angle</button>
        {!angles.length && <button className="button primary" onClick={inspectFrame} disabled={!ready || busy || !online}>Inspect frame</button>}
      </> : liveAvailable && <button className="button primary" onClick={startCamera} disabled={starting}>
        <Icon name="camera" size={18}/> {starting ? 'Starting camera…' : 'Start camera'}
      </button>}
      {!liveAvailable && <>
        <input type="file" ref={picker} accept="image/*" capture="environment" hidden
          onChange={event => { addAngle(event.target.files[0]); event.target.value = '' }}/>
        <button className="button secondary" disabled={busy || angles.length >= 4} onClick={() => picker.current?.click()}>
          <Icon name="camera" size={18}/> Take angle photo
        </button>
      </>}
      {!!angles.length && <button className="button primary" disabled={busy || !online}
        onClick={() => onInspect(angles)}>Inspect {angles.length === 1 ? '1 photo' : `all ${angles.length} angles`}</button>}
    </div>
    {!!angles.length && <ul className="angle-list" aria-label="Captured angles">
      {angles.map((photo, index) => <AnglePreview key={index} photo={photo} index={index} busy={busy}
        onRemove={() => setAngles(previous => previous.filter((_, position) => position !== index))}/>)}
    </ul>}
  </section>
}

function AnglePreview({ photo, index, busy, onRemove }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const preview = URL.createObjectURL(photo)
    setUrl(preview)
    return () => URL.revokeObjectURL(preview)
  }, [photo])
  return <li>
    {url && <img src={url} alt={`Angle ${index + 1}`}/>}
    <button type="button" className="button secondary" disabled={busy} onClick={onRemove}
      aria-label={`Remove angle ${index + 1}`}>Remove</button>
  </li>
}
