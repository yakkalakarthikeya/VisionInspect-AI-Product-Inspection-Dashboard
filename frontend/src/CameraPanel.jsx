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
    if (!stream || !ready || !auto || busy || !online) return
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
  }, [stream, ready, auto, busy, online, capture, onRecognize, onError, setAuto])

  async function inspectFrame() {
    try { await onInspect(await capture()) } catch (error) { onError(error.message) }
  }
  return <section className="card camera-card">
    <div className="card-heading">
      <div className="heading-icon"><Icon name="camera"/></div>
      <div><h2>Camera feed</h2><p>Live view of the product</p></div>
      <span className={'feed-state ' + (stream ? 'live' : '')}><i/>{stream ? 'Live' : 'Standby'}</span>
    </div>
    <div className={'viewport ' + (stream ? 'viewport-live' : '')}>
      {stream ? <video ref={video} muted playsInline onLoadedData={() => setReady(true)}/> : <CameraPlaceholder/>}
      {stream && <span className="video-badge"><i/> CAMERA ACTIVE</span>}
    </div>
    <div className="camera-actions">
      {stream ? <>
        <button className="button secondary" onClick={stopCamera}><Icon name="stop" size={17}/> Stop camera</button>
        <button className="button primary" onClick={inspectFrame} disabled={!ready || busy || !online}><Icon name="scan" size={18}/> Inspect frame</button>
      </> : <button className="button primary" onClick={startCamera} disabled={starting}>
        <Icon name="camera" size={18}/> {starting ? 'Starting camera…' : 'Start camera'}
      </button>}
      <span className="action-hint">{stream ? 'Capture the current view for a full report' : 'Browser permission required'}</span>
    </div>
  </section>
}
