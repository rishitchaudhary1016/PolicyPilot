// 🎤 Speech to text using the browser's built-in Web Speech API (free, no server
// needed). Works in Chrome and Edge. The spoken text is ADDED to the box, and HR
// can edit it before sending.
import { useEffect, useRef, useState } from 'react'

const SpeechRecognition = typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition)

export default function MicButton({ onText }) {
  const [listening, setListening] = useState(false)
  const recRef = useRef(null)

  useEffect(() => () => recRef.current && recRef.current.abort(), [])

  if (!SpeechRecognition) {
    return (
      <button type="button" className="btn ghost small" disabled title="Speech input needs Chrome or Edge">
        🎤
      </button>
    )
  }

  const toggle = () => {
    if (listening) {
      recRef.current && recRef.current.stop()
      return
    }
    const rec = new SpeechRecognition()
    rec.lang = 'en-IN'
    rec.interimResults = false
    rec.continuous = true
    rec.onresult = (e) => {
      let text = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) text += e.results[i][0].transcript
      }
      if (text.trim()) onText(text.trim())
    }
    rec.onend = () => setListening(false)
    rec.onerror = () => setListening(false)
    recRef.current = rec
    rec.start()
    setListening(true)
  }

  return (
    <button
      type="button"
      className={`btn small ${listening ? 'danger' : 'ghost'}`}
      onClick={toggle}
      title={listening ? 'Stop listening' : 'Speak your answer'}
    >
      {listening ? '⏹ Stop' : '🎤'}
    </button>
  )
}
