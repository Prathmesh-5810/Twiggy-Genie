import React, { useState } from 'react'

export default function Auth({ onAuth }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [isRegister, setIsRegister] = useState(false)
  const [err, setErr] = useState('')

  async function submit() {
    setErr('')
    const r = await fetch('/api/auth/' + (isRegister ? 'register' : 'login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    })
    if (!r.ok) { setErr(await r.text()); return }
    const data = await r.json()
    onAuth(data.token || data.access_token)
  }

  return (
    <div className="auth-card">
      <h2>{isRegister ? 'Register' : 'Login'}</h2>
      <input value={email} onChange={e => setEmail(e.target.value)} placeholder="email" />
      <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="password (min 8)" />
      {err && <div className="err">{err}</div>}
      <div className="auth-actions">
        <button className="btn primary" onClick={submit}>{isRegister ? 'Register' : 'Login'}</button>
        <button className="btn" onClick={() => setIsRegister(!isRegister)}>{isRegister ? 'Have account? Login' : 'New? Register'}</button>
      </div>
    </div>
  )
}
