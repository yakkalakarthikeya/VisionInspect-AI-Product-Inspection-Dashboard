import { useEffect, useState } from 'react'
import { Icon } from './icons'
import { request } from './api'

function EvidenceImage({ record }) {
  const { result } = record
  const { width, height } = result.quality
  const boxes = result.findings.filter(f => f.defect.box && f.verdict !== 'unsupported')
  if (!boxes.length) return <img src={record.image_url} alt="Inspected product"/>
  return <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Product with detected regions">
    <image href={record.image_url} width={width} height={height}/>
    {boxes.map((f, i) => {
      const b = f.defect.box
      return <rect key={i} x={b.x1 * width / 1000} y={b.y1 * height / 1000}
        width={(b.x2 - b.x1) * width / 1000} height={(b.y2 - b.y1) * height / 1000}
        fill="none" stroke="#ff6547" strokeWidth={Math.max(width, height) / 150}/>
    })}
  </svg>
}

const limits = { brand: 120, model_name: 120, manufacturer: 120, made_in: 120, manufactured_on: 80, batch: 100, specifications: 320 }

function ProductReview({ record, onConfirm, busy, health }) {
  const { result: { recognition: rec, model_config_used: config }, report } = record
  const [products, setProducts] = useState([])
  const [product, setProduct] = useState(report.product_id === 'other' ? '' : report.product_id || '')
  const [profile, setProfile] = useState(health?.profiles?.find(p => p.id === config.profile)?.id || '')
  const [fields, setFields] = useState({})
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    request('/api/products').then(setProducts).catch(e => setError(e.message))
  }, [])
  function changeProduct(id) {
    setProduct(id)
    setFields({})
    setProfile('')
  }
  function setLabel(next) {
    const invalid = next && (!['image/jpeg','image/png','image/webp'].includes(next.type) || next.size > 20 * 1024 ** 2)
    setError(invalid ? 'Choose a JPEG, PNG or WEBP label photo up to 20 MB.' : '')
    setFile(invalid ? null : next)
  }
  function submit(event) {
    event.preventDefault()
    const changes = Object.fromEntries(Object.entries(fields).filter(([key, value]) =>
      value.trim() !== (product === report.product_id ? rec[key] || '' : '')))
    onConfirm({ id: record.id, product, changes, file, profile })
  }
  return <details className="product-review">
    <summary><Icon name="scan" size={18}/> Confirm product, scan a label or edit details</summary>
    <form onSubmit={submit}>
      <p>Choose the item to inspect. A new report will be saved alongside the original.</p>
      {!!rec.candidates?.length && <div className="candidate-list">{rec.candidates.filter(c => c.id !== 'other').slice(0,3).map(c =>
        <button type="button" key={c.id} aria-pressed={product === c.id} onClick={() => changeProduct(c.id)}>{c.label}</button>)}</div>}
      <div className="review-grid">
        <label>Product type
          <select value={product} onChange={e => changeProduct(e.target.value)} required>
            <option value="">Select product</option>
            {products.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        {!!health?.profiles?.length && <label>Defect profile
          <select value={profile} onChange={e => setProfile(e.target.value)}>
            <option value="">Automatic matching</option>
            {health.profiles.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>}
        <label className="label-upload">Label close-up (optional)
          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => setLabel(e.target.files[0])}/>
        </label>
      </div>
      <p>Use a sharp photo of the label on this unit. Only the original product photo is checked for damage.</p>
      <div className="review-grid">
        {report.fields.map(({key, label, value}) => <label key={key}>{label}
          <input maxLength={limits[key]} value={fields[key] ?? (product === report.product_id ? value || '' : '')}
            placeholder={key === 'made_in' ? 'Country or place printed on unit' : 'Optional'}
            onChange={e => setFields({...fields, [key]: e.target.value})}/>
        </label>)}
      </div>
      <p>Edited values take priority over label readings. Check the printed origin separately from the brand’s address.</p>
      {error && <p role="alert">{error}</p>}
      <button className="button primary" disabled={!product || busy || !!error}>
        {busy ? 'Inspecting…' : 'Confirm & create report'} <Icon name="arrow" size={16}/>
      </button>
    </form>
  </details>
}

function Finding({ finding, imageUrl, number, quality }) {
  const { defect: d, verdict } = finding
  const b = d.box
  const w = quality.width / 1000, h = quality.height / 1000
  return <article className="damage-finding">
    {b && verdict !== 'unsupported' && <svg viewBox={`${b.x1*w} ${b.y1*h} ${(b.x2-b.x1)*w} ${(b.y2-b.y1)*h}`} role="img" aria-label={`Detail of ${d.location}`}>
      <image href={imageUrl} width={quality.width} height={quality.height}/>
    </svg>}
    <div><small>{String(number).padStart(2,'0')} &nbsp; / &nbsp; {verdict === 'uncertain' ? 'Needs review' : verdict}</small>
      <h4>{d.name}</h4>
      <p>{d.location} · Severity {d.severity}</p>
      <p>{d.description}</p>
      {d.description !== d.evidence && <p>{d.evidence}</p>}
      <small>{d.uncertainty}</small>
    </div>
  </article>
}

export function ResultPanel({ record, onConfirm, busy, health }) {
  if (!record) return null
  if (!record.report) return <div className="hardware-warning">Restart the inspection backend and refresh the page to load the updated report.</div>
  const { report, result } = record
  const { recognition: rec, quality } = result
  const close = rec.candidates?.length > 1 && rec.candidates[0].similarity - rec.candidates[1].similarity < .02
  const notes = result.analysis.notes.filter(n => n !== report.explanation)
  const hasScan = report.fields.some(f => f.source?.endsWith('photo'))
  return <section className="card result-card dossier" aria-label="Visual inspection report">
    <header className="dossier-bar">
      <Icon name="scan" size={24}/>
      <div><h2>Visual inspection report</h2><small>{new Date(record.created_at).toLocaleString()} · {record.id.slice(0,8)}</small></div>
      <a className="button report-download" href={record.report_url} download><Icon name="download" size={17}/> Download PDF</a>
    </header>
    <div className="dossier-body">
      <div className="report-hero">
        <a href={record.image_url} className="report-photo" aria-label="Open full product photo" target="_blank" rel="noreferrer"><EvidenceImage record={record}/></a>
        <div className="report-intro">
          <span className="eyebrow">{rec.user_confirmed ? 'CONFIRMED PRODUCT' : 'SUGGESTED PRODUCT'} &nbsp; / &nbsp; {rec.category}</span>
          <h3>{rec.product_name}</h3>
          <p>{report.overview}</p>
          <div className={`verdict ${report.tone}`}>{report.status}{report.grade !== 'Ungraded' && <span>Grade · {report.grade}</span>}</div>
          {close && !rec.user_confirmed && <small>Another close match is {rec.candidates[1].label}. Confirm the item below.</small>}
        </div>
      </div>
      <h3 className="report-divider"><span>01</span>Product and manufacturing details</h3>
      <dl className="product-grid">
        {report.fields.filter(f => f.value || ['brand','manufacturer','made_in','model_name'].includes(f.key)).map(f =>
          <div key={f.key}><dt>{f.label}</dt><dd className={f.value ? '' : 'unknown'}>{f.value || 'Unconfirmed'}</dd>
            {f.source && <small>{f.source}</small>}</div>)}
      </dl>
      {hasScan && <p>Verify automatically read text against the original label.</p>}
      {rec.label_status === 'unavailable' && <p>Label reading is unavailable. You can enter verified details below.</p>}
      {rec.label_status === 'unreadable' && <p>No reliable markings were read. A close-up of the label can help.</p>}
      {rec.label_status === 'not_scanned' && <p>This record has no label scan. Confirm the product below to run the latest checks.</p>}
      {health?.engine !== 'Qwen2.5-VL' && <ProductReview key={record.id} {...{ record, onConfirm, busy, health }}/>}
      <h3 className="report-divider"><span>02</span>Damage assessment</h3>
      {result.findings.length ? result.findings.map((finding,i) =>
        <Finding key={i} finding={finding} imageUrl={record.image_url} number={i+1} quality={quality}/>) : <p>{report.explanation}</p>}
      {(result.visualizations || []).map((v,i) => <figure key={i} className="anomaly-view">
        <img src={v.image_data_url} alt="Anomaly heatmap overlay"/><figcaption>{v.caption}</figcaption></figure>)}
      <div className="next-action"><Icon name="arrow" size={20}/><div><small>RECOMMENDED NEXT STEP</small><strong>{report.action}</strong></div></div>
      <h3 className="report-divider"><span>03</span>Inspection scope</h3>
      <div className="scope-line">{report.method} · {quality.width} × {quality.height} px · {result.elapsed_seconds.toFixed(2)} s</div>
      {!!quality.notes.length && <p className="quality-note">{quality.notes.join(' ')}</p>}
      <p>Review areas · {result.criteria.join(' · ')}</p>
      <details className="scope-details"><summary>How to interpret this result</summary>
        {result.findings.map((f,i) => <p key={i}>{f.defect.name} · {f.review_note}</p>)}
        {notes.map((n,i) => <p key={i}>{n}</p>)}
        <p>{rec.uncertainty}</p><p>{result.assessment.limitations.join(' ')}</p>
      </details>
    </div>
  </section>
}
