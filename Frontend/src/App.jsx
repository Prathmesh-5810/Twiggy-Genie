import React, { useState, useEffect, useRef } from 'react'
import Header from './components/Header'
import Auth from './components/Auth'
import Chat from './components/Chat'
import Cart from './components/Cart'
import Orders from './components/Orders'

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('token') || '')
  const [dark, setDark] = useState(false)
  const [notifications, setNotifications] = useState(0)
  const [cart, setCart] = useState(null)
  const [orders, setOrders] = useState([])
  const [cartOpen, setCartOpen] = useState(false)
  const [lastPreviewCid, setLastPreviewCid] = useState(null)
  const [lastPreviewTotal, setLastPreviewTotal] = useState(0)
  const prevStatus = useRef({})

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
  }, [dark])

  useEffect(() => {
    if (token) {
      refreshCart()
      refreshOrders()
      const iv = setInterval(refreshOrders, 5000)
      return () => clearInterval(iv)
    }
  }, [token])

  async function refreshCart() {
    if (!token) return
    try {
      const r = await fetch('/api/chat/cart', { headers: { Authorization: 'Bearer ' + token } })
      if (r.ok) setCart(await r.json())
    } catch (e) { console.error('refreshCart', e) }
  }

  async function refreshOrders() {
    if (!token) return
    try {
      const r = await fetch('/api/orders', { headers: { Authorization: 'Bearer ' + token } })
      if (!r.ok) return
      const data = await r.json()
      const list = Array.isArray(data) ? data : (data.items || [])
      let changed = 0
      list.forEach(o => {
        const prev = prevStatus.current[o.id]
        if (prev && prev !== o.status) changed++
        prevStatus.current[o.id] = o.status
      })
      if (changed > 0) setNotifications(n => n + changed)
      setOrders(list)
    } catch (e) { console.error('refreshOrders', e) }
  }

  async function updateCartItem(id, qty) {
    if (qty < 1) { await removeCartItem(id); return }
    const r = await fetch('/api/cart/items/' + id, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify({ quantity: qty }),
    })
    if (r.ok) { setCart(await r.json()); refreshCart() }
  }

  async function removeCartItem(id) {
    const r = await fetch('/api/cart/items/' + id, {
      method: 'DELETE',
      headers: { Authorization: 'Bearer ' + token },
    })
    if (r.ok) { setCart(await r.json()); refreshCart() }
  }

  async function cancelOrder(oid) {
    const r = await fetch('/api/orders/' + oid + '/cancel', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token },
    })
    if (r.ok) refreshOrders()
  }

  async function confirmOrder(cartObj, highValue) {
    if (!lastPreviewCid) {
      alert('Preview an order in chat first.')
      return
    }
    const r = await fetch('/api/chat/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify({ confirmation_id: lastPreviewCid, high_value_confirmed: highValue }),
    })
    if (r.ok) {
      alert('Confirmed. Now ask the chat to place the order.')
    } else {
      alert('Confirm failed: ' + await r.text())
    }
  }

  function logout() {
    setToken('')
    localStorage.removeItem('token')
    setCart(null)
    setOrders([])
  }

  if (!token) {
    return (
      <div className="app auth-mode">
        <Header dark={dark} setDark={setDark} notifications={0} clearNotifications={() => {}} onLogout={() => {}} loggedIn={false} />
        <Auth onAuth={t => { setToken(t); localStorage.setItem('token', t) }} />
      </div>
    )
  }

  return (
    <div className="app">
      <Header dark={dark} setDark={setDark} notifications={notifications} clearNotifications={() => setNotifications(0)} onLogout={logout} loggedIn={true} />
      <div className="layout">
        <div className="chat-col">
          <Chat token={token} onCartChange={refreshCart} onPreview={(cid, total) => { setLastPreviewCid(cid); setLastPreviewTotal(total) }} />
        </div>
        <div className={'bill-col' + (cartOpen ? ' open' : '')}>
          <Cart cart={cart} onUpdateQty={updateCartItem} onRemove={removeCartItem} onConfirm={c => confirmOrder(c, false)} onConfirmHigh={c => confirmOrder(c, true)} pendingConfirm={null} />
          <Orders orders={orders} onCancel={cancelOrder} token={token} />
        </div>
      </div>
      <button className="cart-toggle" onClick={() => setCartOpen(!cartOpen)}>Bill</button>
    </div>
  )
}
