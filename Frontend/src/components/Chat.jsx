import React, { useState, useRef, useEffect } from 'react'

const EXAMPLES = [
  'veg food under 300',
  'show me south indian restaurants',
  'add the first dish to my cart',
  'track my last order',
]

export default function Chat({ token, onCartChange, onPreview }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [typing, setTyping] = useState(false)
  const endRef = useRef(null)

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, typing])

  async function send(text) {
    const msg = (text || input).trim()
    if (!msg || streaming) return
    setInput('')
    setMessages(prev => [...prev, { role: 'user', content: msg }])
    setStreaming(true)
    setTyping(true)
    let assistantIdx = null
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify({ message: msg }),
      })
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop()
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          try {
            const ev = JSON.parse(line.slice(6))
            if (ev.type === 'text') {
              setTyping(false)
              setMessages(prev => {
                if (assistantIdx === null || assistantIdx >= prev.length) {
                  assistantIdx = prev.length
                  return [...prev, { role: 'assistant', content: ev.delta, traces: [] }]
                }
                const next = [...prev]
                next[assistantIdx] = { ...next[assistantIdx], content: next[assistantIdx].content + ev.delta }
                return next
              })
            } else if (ev.type === 'tool_result') {
              setMessages(prev => {
                if (assistantIdx !== null && assistantIdx < prev.length) {
                  const next = [...prev]
                  next[assistantIdx] = { ...next[assistantIdx], traces: [...(next[assistantIdx].traces || []), ev] }
                  return next
                }
                return [...prev, { role: 'tool', content: ev.name + ': ' + JSON.stringify(ev.result) }]
              })
              if (ev.name === 'preview_order' && ev.result && ev.result.confirmation_id) {
                onPreview(ev.result.confirmation_id, ev.result.total)
              }
            } else if (ev.type === 'done') {
              setMessages(prev => prev.map((m, i) => i === assistantIdx ? { ...m, final: true } : m))
              assistantIdx = null
              onCartChange()
            }
          } catch (e) {}
        }
      }
    } finally {
      setStreaming(false)
      setTyping(false)
    }
  }

  return (
    <div className="chat-panel">
      <div className="messages">
        {messages.length === 0 && (
          <div className="welcome">
            <p>Welcome! Ask me about food, restaurants, or your cart.</p>
            <div className="examples">
              {EXAMPLES.map((e, i) => (
                <button key={i} className="example" onClick={() => send(e)}>{e}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={'msg ' + m.role}>
            <span className="label">{m.role}</span>
            <div className="content">{m.content}</div>
            {m.traces && m.traces.length > 0 && (
              <details className="trace">
                <summary>tool calls ({m.traces.length})</summary>
                {m.traces.map((t, j) => (
                  <pre key={j}>{t.name}: {JSON.stringify(t.result, null, 2)}</pre>
                ))}
              </details>
            )}
          </div>
        ))}
        {typing && <div className="msg assistant typing"><span className="label">assistant</span><div className="content">typing…</div></div>}
        <div ref={endRef} />
      </div>
      <div className="input-row">
        <input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && send()} placeholder="Ask about food..." disabled={streaming} />
        <button onClick={() => send()} disabled={streaming || !input.trim()}>Send</button>
      </div>
    </div>
  )
}
