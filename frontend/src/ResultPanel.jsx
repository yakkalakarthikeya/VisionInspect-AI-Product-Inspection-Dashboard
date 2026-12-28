import { Icon } from './icons'

function EvidenceImage({ record }) {
  const { result } = record
  const width = result.quality.width
  const height = result.quality.height
  const boxes = result.findings.filter(f => f.defect.box)
  if (!boxes.length) return <img className="evidence-photo" src={record.image_url} alt="Inspected product"/>
  return <svg className="evidence-photo" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Product with detected regions">
    <image href={record.image_url} width={width} height={height}/>
    {boxes.map((f, i) => {
      const b = f.defect.box
      return <rect key={i} x={b.x1 * width / 1000} y={b.y1 * height / 1000}
        width={(b.x2 - b.x1) * width / 1000} height={(b.y2 - b.y1) * height / 1000}
        fill="none" stroke="#e45135" strokeWidth={Math.max(width, height) / 180}/>
    })}
  </svg>
}

export function ResultPanel({ record }) {
  if (!record) return null
  const { result } = record
  const supported = result.findings.filter(f => f.verdict === 'supported').length
  const setupRequired = result.analysis.notes?.some(note => note.startsWith('No matching defect profile'))
  return <section className="card result-card">
    <div className="card-heading">
      <div className="heading-icon"><Icon name="file"/></div>
      <div><h2>Inspection report</h2><p>{new Date(record.created_at).toLocaleString()}</p></div>
      <a className="button secondary report-download" href={record.report_url} download><Icon name="download" size={17}/> PDF report</a>
    </div>
    <div className="result-body">
      <div className="result-overview">
        <EvidenceImage record={record}/>
        <div className="result-summary">
          <span className="eyebrow">VISUAL CONDITION</span>
          <h3>{setupRequired ? 'Defect setup required' : result.assessment.grade}</h3>
          <p>{result.assessment.explanation}</p>
          <div className="meta-line">{result.recognition.product_name} · {result.recognition.category} · Quality {result.quality.status}</div>
        </div>
      </div>
      {result.recognition.uncertainty?.startsWith('Florence-2 caption:') &&
        <p><b>Visual description</b> · {result.recognition.uncertainty.slice('Florence-2 caption:'.length).trim()}</p>}
      <h3 className="section-label">Findings <span>{supported} supported</span></h3>
      {result.findings.length ? <div className="finding-list">{result.findings.map((f, i) =>
        <div className="finding" key={i}>
          <div className="finding-title"><strong>{f.defect.name}</strong><span className="tag">{f.verdict} · {f.defect.severity}</span></div>
          <p>{f.defect.description}</p>
          <p><b>Approximate location</b> · {f.defect.location}</p>
          <p><b>Evidence</b> · {f.defect.evidence}</p>
          <p><b>Review</b> · {f.review_note}</p>
          <p><b>Uncertainty</b> · {f.defect.uncertainty}</p>
        </div>)}</div> : <p>{result.analysis.complete
          ? 'No configured defect was detected in this view.'
          : 'A reliable defect grade is unavailable. See the inspection notes.'}</p>}
      {(result.visualizations || []).map((v, i) => <div className="anomaly-view" key={i}>
        <h3 className="section-label">PatchCore anomaly map</h3>
        <img src={v.image_data_url} alt="Anomaly heatmap overlay"/>
        <p>{v.caption}</p>
      </div>)}
      {!!result.analysis.notes?.length && <div className="inspection-notes">
        <h3 className="section-label">Inspection notes</h3>
        {result.analysis.notes.map((note, i) => <p key={i}>{note}</p>)}
      </div>}
      <div className="notice"><Icon name="shield" size={18}/><span>{result.assessment.limitations.join(' ')}</span></div>
    </div>
  </section>
}
