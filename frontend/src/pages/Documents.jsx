// HR: upload documents / new versions, see versions. Employees: browse what they may read.
import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import { useAuth } from '../auth'

function UploadForm({ docs, onDone }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [audience, setAudience] = useState('everyone')
  const [versionOf, setVersionOf] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    form.append('title', versionOf ? '' : title)
    if (!versionOf) form.append('audience', audience)
    if (versionOf) form.append('document_id', versionOf)
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const res = await api('/documents', { method: 'POST', form })
      setResult(res)
      setFile(null)
      setTitle('')
      setVersionOf('')
      e.target.reset()
      onDone()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <h3>Upload a document</h3>
      <div className="form-grid">
        <label>File (PDF, DOCX, TXT, MD)
          <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files[0])} required />
        </label>
        <label>This is…
          <select value={versionOf} onChange={(e) => setVersionOf(e.target.value)}>
            <option value="">A new document</option>
            {docs.map((d) => <option key={d.id} value={d.id}>A new version of "{d.title}"</option>)}
          </select>
        </label>
        {!versionOf && (
          <>
            <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Leave Policy (defaults to file name)" /></label>
            <label>Who can see it
              <select value={audience} onChange={(e) => setAudience(e.target.value)}>
                <option value="everyone">Everyone</option>
                <option value="hr_only">HR and owner only (never used for employee answers)</option>
              </select>
            </label>
          </>
        )}
      </div>
      {versionOf && <p className="muted small">The new version replaces the old one for answering immediately. Employees get a "what changed" summary.</p>}
      {error && <div className="alert error">{error}</div>}
      <button className="btn primary" disabled={busy || !file}>{busy ? 'Reading and indexing…' : 'Upload'}</button>
      {result && (
        <div className="alert success">
          <div>✅ "{result.document.title}" v{result.version_no} is live ({result.chunks} passages indexed).</div>
          {result.change_summary && <div className="small pre">What changed:{'\n'}{result.change_summary}</div>}
          {result.contradictions.length > 0 && <div>⚠️ {result.contradictions.length} possible contradiction(s) with other documents - see Contradictions.</div>}
          {result.stale_answers > 0 && <div>💾 {result.stale_answers} saved answer(s) flagged for re-check - see Saved answers.</div>}
        </div>
      )}
    </form>
  )
}

function DocRow({ doc, isHR, onChange }) {
  const [detail, setDetail] = useState(null)
  const [text, setText] = useState(null)
  const toggle = async () => setDetail(detail ? null : await api(`/documents/${doc.id}`))
  const showText = async () => setText(text ? null : (await api(`/documents/${doc.id}/text`)).text)
  const archive = async () => {
    if (!confirm(`Archive "${doc.title}"? It will no longer be used for answers.`)) return
    await api(`/documents/${doc.id}`, { method: 'DELETE' })
    onChange()
  }
  return (
    <div className="card doc-row">
      <div className="row between">
        <div>
          <strong>{doc.title}</strong> <span className="muted">v{doc.current_version}</span>
          {doc.audience === 'hr_only' && <span className="role-tag hr">HR only</span>}
          <div className="muted tiny">Updated {fmtDate(doc.updated_at)} · {doc.version_count} version(s)</div>
        </div>
        <div className="row gap">
          <button className="btn ghost small" onClick={showText}>{text ? 'Hide text' : 'Read'}</button>
          {isHR && <button className="btn ghost small" onClick={toggle}>{detail ? 'Hide versions' : 'Versions'}</button>}
          {isHR && <button className="btn ghost small" onClick={archive}>Archive</button>}
        </div>
      </div>
      {text && <pre className="doc-text">{text}</pre>}
      {detail && (
        <table className="table">
          <thead><tr><th>Version</th><th>File</th><th>Uploaded</th><th>Status</th><th>What changed</th></tr></thead>
          <tbody>
            {detail.versions.map((v) => (
              <tr key={v.id}>
                <td>v{v.version_no}</td><td>{v.filename}</td><td>{fmtDate(v.uploaded_at)}</td>
                <td>{v.is_current ? <span className="status answered">Current</span> : <span className="muted">Replaced</span>}</td>
                <td className="small pre">{v.change_summary || '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function Documents() {
  const { isHR } = useAuth()
  const [docs, setDocs] = useState([])
  const load = () => api('/documents').then(setDocs)
  useEffect(() => {
    load()
  }, [])
  return (
    <div>
      <h1>Documents</h1>
      {isHR && <UploadForm docs={docs} onDone={load} />}
      <h3>{docs.length} document{docs.length === 1 ? '' : 's'}</h3>
      {docs.map((d) => <DocRow key={d.id} doc={d} isHR={isHR} onChange={load} />)}
    </div>
  )
}
