import React, { useState } from 'react'
import { Eye, X } from 'lucide-react'

export default function Orders({ orders, onCancel, token }) {
  const [tracking, setTracking] = useState(null)

  return (
    <div className="orders">
      <h4>Orders</h4>
      {orders.length === 0 && <div className="empty">No orders yet</div>}
      {orders.map(o => (
        <div key={o.id} className="order-line">
          <span>#{o.id} {o.status}</span>
          <div className="order-actions">
            <button className="track-pill" onClick={() => setTracking(o)}>
              <Eye size={14} /> Track order
            </button>
            {(o.status === 'PLACED' || o.status === 'ACCEPTED') && (
              <button className="btn sm" onClick={() => onCancel(o.id)}>Cancel</button>
            )}
          </div>
        </div>
      ))}
      {tracking && (
        <div className="modal-backdrop" onClick={() => setTracking(null)}>
          <div className="modal" onClick={e => e.stopPropagation()}>
            <h3>Order #{tracking.id}</h3>
            <p>Status: {tracking.status}</p>
            <p>Total: {tracking.total_amount}</p>
            <button className="btn" onClick={() => setTracking(null)}>Close</button>
          </div>
        </div>
      )}
    </div>
  )
}
