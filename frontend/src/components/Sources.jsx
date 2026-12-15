// Shows where an answer came from: a document (with page/section) or a saved HR answer.
import { useState } from 'react'

export default function Sources({ sources }) {
  const [openIdx, setOpenIdx] = useState(null)
  if (!sources || sources.length === 0) return null
  return (
    <div className="sources">
      <div className="sources-title">Source{sources.length > 1 ? 's' : ''}</div>
      {sources.map((s, i) => (
        <div key={i} className="source">
          {s.type === 'hr_answer' ? (
            <span>💬 {s.label}</span>
          ) : (
            <>
              <button className="link-btn" onClick={() => setOpenIdx(openIdx === i ? null : i)}>
                📄 {s.label}
              </button>
              {openIdx === i && <blockquote className="excerpt">{s.excerpt}</blockquote>}
            </>
          )}
        </div>
      ))}
    </div>
  )
}
