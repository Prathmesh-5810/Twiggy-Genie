import React from 'react'
import { Bell, Sun, Moon } from 'lucide-react'

export default function Header({ dark, setDark, notifications, clearNotifications, onLogout, loggedIn }) {
  return (
    <header className="app-header">
      <h1>Twiggy Genie</h1>
      <div className="header-actions">
        <button className="bell" onClick={clearNotifications} aria-label="notifications">
          <Bell size={20} />
          {notifications > 0 && <span className="bell-badge">{notifications}</span>}
        </button>
        <button className="btn icon" onClick={() => setDark(!dark)} aria-label="theme">
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
        {loggedIn && <button className="btn" onClick={onLogout}>Logout</button>}
      </div>
    </header>
  )
}
