import React from 'react'
import { ShoppingBag } from 'lucide-react'

export default function Cart({ cart, onUpdateQty, onRemove, onConfirm, onConfirmHigh, pendingConfirm }) {
  return (
    <div className="bill">
      <h3>Restaurant Bill</h3>
      {!cart || !cart.items || cart.items.length === 0 ? (
        <div className="empty">Empty cart</div>
      ) : (
        <>
          {cart.items.map(it => (
            <div key={it.id} className="bill-line">
              <span>{it.dish_name}</span>
              <span className="qty">
                <button className="btn sm" onClick={() => onUpdateQty(it.id, it.quantity - 1)}>-</button>
                <span>{it.quantity}</span>
                <button className="btn sm" onClick={() => onUpdateQty(it.id, it.quantity + 1)}>+</button>
                <button className="btn sm danger" onClick={() => onRemove(it.id)}>x</button>
              </span>
            </div>
          ))}
          <div className="bill-total">Total: {cart.total}</div>
          {cart.budget != null && (
            <div className="budget">Budget left: {cart.budget - cart.total}</div>
          )}
          <div className="confirm-area">
            <button className="confirm-btn glow" onClick={() => onConfirm(cart)}>Confirm order</button>
            {cart.total > 2000 && (
              <button className="confirm-btn glow" onClick={() => onConfirmHigh(cart)} style={{ marginLeft: 8 }}>Confirm high value</button>
            )}
          </div>
        </>
      )}
    </div>
  )
}
