
import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { DishCard } from './StructuredBlocks'

export function OverviewPanel({ onAskAgent }) {
  const [summary, setSummary] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.getBusinessSummary().then(setSummary).catch((err) => setError(err.message))
  }, [])

  if (error) return <div className="pm-error-banner">{error}</div>
  if (!summary) return <div className="pm-loading">Loading live business summary from PostgreSQL...</div>

  const c = summary.counts || {}

  return (
    <div className="pm-panel-stack">
      <div className="pm-section-header">
        <h2>Business Overview ({summary.as_of_date})</h2>
        <button type="button" className="pm-btn-primary" onClick={() => onAskAgent("Summarize today's business activities.")}>
          Ask Bon Apetite Agent
        </button>
      </div>

      <div className="pm-kv-grid">
        <div className="pm-kv-box"><div className="pm-kv-label">Upcoming Events (30d)</div><div className="pm-kv-value">{c.upcoming_events_30d}</div></div>
        <div className="pm-kv-box"><div className="pm-kv-label">Pending Enquiries</div><div className="pm-kv-value">{c.pending_enquiries}</div></div>
        <div className="pm-kv-box"><div className="pm-kv-label">Incomplete Enquiries</div><div className="pm-kv-value">{c.incomplete_enquiries}</div></div>
        <div className="pm-kv-box"><div className="pm-kv-label">Draft Quotations</div><div className="pm-kv-value">{c.quotations_awaiting_approval}</div></div>
      </div>

      <div className="pm-block-card">
        <h3 className="pm-block-title">Upcoming Events</h3>
        {summary.upcoming_events?.length ? (
          <table className="pm-table">
            <thead><tr><th>Event</th><th>Date</th><th>Location</th><th>Guests</th><th>Status</th></tr></thead>
            <tbody>
              {summary.upcoming_events.map((ev) => (
                <tr key={ev.event_id}>
                  <td><strong>{ev.event_name}</strong></td>
                  <td>{ev.event_date}</td>
                  <td>{ev.event_location}</td>
                  <td>{ev.guest_count}</td>
                  <td><span className="pm-badge neutral">{ev.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="pm-dish-desc">No upcoming events scheduled.</p>
        )}
      </div>

      <div className="pm-block-card">
        <h3 className="pm-block-title">Pending Enquiries</h3>
        {summary.pending_enquiries?.length ? (
          <table className="pm-table">
            <thead><tr><th>Customer</th><th>Event Type</th><th>Date</th><th>Guests</th><th>Missing Details</th></tr></thead>
            <tbody>
              {summary.pending_enquiries.map((enq) => (
                <tr key={enq.enquiry_id}>
                  <td><strong>{enq.customer_name || `#${enq.customer_id}`}</strong></td>
                  <td>{enq.event_type}</td>
                  <td>{enq.event_date}</td>
                  <td>{enq.guest_count}</td>
                  <td>{enq.missing_fields?.length ? enq.missing_fields.join(', ') : 'Complete'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="pm-dish-desc">No pending enquiries.</p>
        )}
      </div>
    </div>
  )
}

export function MenuStudioPanel({ onAskAgent, isOwner = false }) {
  const [dishes, setDishes] = useState([])
  const [packages, setPackages] = useState([])
  const [filterType, setFilterType] = useState('All')
  const [error, setError] = useState('')
  const [showAdd, setShowAdd] = useState(false)

  const [form, setForm] = useState({
    name: '',
    category: 'Starter',
    food_type: 'Vegetarian',
    cuisine: 'Indian',
    serving_size: '',
    price_per_serving: '',
    description: '',
    image_url: '',
  })

  const loadData = () => {
    Promise.all([api.getDishes(), api.getMenuPackages()])
      .then(([d, p]) => {
        setDishes(d)
        setPackages(p)
      })
      .catch((err) => setError(err.message))
  }

  useEffect(() => {
    loadData()
  }, [])

  const handleCreateDish = async (e) => {
    e.preventDefault()

    if (!isOwner) return

    setError('')

    try {
      await api.createDish({
        ...form,
        price_per_serving: Number(form.price_per_serving),
        cuisine: form.cuisine || null,
        serving_size: form.serving_size || null,
        description: form.description || null,
        image_url: form.image_url || null,
      })

      setShowAdd(false)

      setForm({
        name: '',
        category: 'Starter',
        food_type: 'Vegetarian',
        cuisine: 'Indian',
        serving_size: '',
        price_per_serving: '',
        description: '',
        image_url: '',
      })

      loadData()
    } catch (err) {
      setError(err.message)
    }
  }

  const visibleDishes = dishes.filter((d) => {
    if (filterType === 'All') return true
    return (d.food_type || '').toLowerCase() === filterType.toLowerCase()
  })

  return (
    <div className="pm-panel-stack">
      <div className="pm-section-header">
        <h2>Menu Studio</h2>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {['All', 'Vegetarian', 'Non-Vegetarian'].map((t) => (
            <button
              key={t}
              type="button"
              className={filterType === t ? 'pm-btn-primary' : 'pm-btn-secondary'}
              onClick={() => setFilterType(t)}
            >
              {t}
            </button>
          ))}

          {isOwner && (
            <button
              type="button"
              className="pm-btn-primary"
              onClick={() => setShowAdd(!showAdd)}
            >
              {showAdd ? 'Close Form' : '+ Add Dish'}
            </button>
          )}
        </div>
      </div>

      {error && <div className="pm-error-banner">{error}</div>}

      {isOwner && showAdd && (
        <form className="pm-block-card" onSubmit={handleCreateDish}>
          <h3 className="pm-block-title">Add New Dish</h3>

          <div className="pm-form-grid">
            <input className="pm-field" required placeholder="Dish Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />

            <input className="pm-field" required placeholder="Category (e.g. Starter, Dessert)" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />

            <select className="pm-field" value={form.food_type} onChange={(e) => setForm({ ...form, food_type: e.target.value })}>
              <option value="Vegetarian">Vegetarian</option>
              <option value="Non-Vegetarian">Non-Vegetarian</option>
            </select>

            <input className="pm-field" required type="number" step="0.01" min="1" placeholder="Price per serving (₹)" value={form.price_per_serving} onChange={(e) => setForm({ ...form, price_per_serving: e.target.value })} />

            <input className="pm-field" placeholder="Cuisine" value={form.cuisine} onChange={(e) => setForm({ ...form, cuisine: e.target.value })} />

            <input className="pm-field" placeholder="Serving Size (e.g. 200 grams)" value={form.serving_size} onChange={(e) => setForm({ ...form, serving_size: e.target.value })} />

            <input className="pm-field" placeholder="Image URL" value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })} />

            <input className="pm-field" placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>

          <div style={{ marginTop: 12 }}>
            <button type="submit" className="pm-btn-primary">Save Dish</button>
          </div>
        </form>
      )}

      <div className="pm-dish-grid">
        {visibleDishes.map((dish) => (
          <DishCard key={dish.id} dish={dish} />
        ))}
      </div>

      <div className="pm-block-card">
        <div className="pm-block-title">
          <span>Menu Packages ({packages.length})</span>

          <button
            type="button"
            className="pm-btn-secondary"
            onClick={() => onAskAgent('Recommend a menu for 100 guests.')}
          >
            Get Menu Recommendations
          </button>
        </div>

        <table className="pm-table">
          <thead>
            <tr><th>Package</th><th>Price / Person</th><th>Included Dishes</th></tr>
          </thead>

          <tbody>
            {packages.map((p) => (
              <tr key={p.id}>
                <td><strong>{p.name}</strong></td>
                <td>₹{Number(p.price_per_person).toFixed(2)}</td>
                <td>{(p.dishes || []).map((d) => `${d.name} (${d.food_type})`).join(', ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function OperationsPanel({ onAskAgent }) {
  const [enquiries, setEnquiries] = useState([])
  const [events, setEvents] = useState([])
  const [quotations, setQuotations] = useState([])
  const [error, setError] = useState('')

  const loadAll = () => {
    Promise.all([api.getEnquiries(), api.getEvents(), api.getQuotations()])
      .then(([enq, ev, q]) => {
        setEnquiries(enq)
        setEvents(ev)
        setQuotations(q)
      })
      .catch((err) => setError(err.message))
  }

  useEffect(() => {
    loadAll()
  }, [])

  return (
    <div className="pm-panel-stack">
      <div className="pm-section-header">
        <h2>Events, Enquiries & Quotations</h2>

        <button type="button" className="pm-btn-primary" onClick={() => onAskAgent('Show quotations awaiting approval.')}>
          Review Quotations with Agent
        </button>
      </div>

      {error && <div className="pm-error-banner">{error}</div>}

      <div className="pm-block-card">
        <h3 className="pm-block-title">Events ({events.length})</h3>

        <table className="pm-table">
          <thead><tr><th>ID</th><th>Event Name</th><th>Date</th><th>Guests</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            {events.map((ev) => (
              <tr key={ev.id}>
                <td>#{ev.id}</td>
                <td><strong>{ev.event_name}</strong></td>
                <td>{ev.event_date}</td>
                <td>{ev.guest_count}</td>
                <td><span className="pm-badge neutral">{ev.status}</span></td>
                <td>
                  <button
                    type="button"
                    className="pm-btn-secondary"
                    onClick={() => onAskAgent(`Prepare a kitchen handover for event #${ev.id}.`)}
                  >
                    Kitchen Handover
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="pm-block-card">
        <h3 className="pm-block-title">Enquiries ({enquiries.length})</h3>

        <table className="pm-table">
          <thead><tr><th>ID</th><th>Event Type</th><th>Date</th><th>Guests</th><th>Preference</th><th>Status</th></tr></thead>
          <tbody>
            {enquiries.map((enq) => (
              <tr key={enq.id}>
                <td>#{enq.id}</td>
                <td>{enq.event_type}</td>
                <td>{enq.event_date}</td>
                <td>{enq.guest_count}</td>
                <td>{enq.food_preference || '—'}</td>
                <td><span className="pm-badge warn">{enq.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="pm-block-card">
        <h3 className="pm-block-title">Quotations ({quotations.length})</h3>

        <table className="pm-table">
          <thead><tr><th>ID</th><th>Event</th><th>Version</th><th>Total</th><th>Status</th></tr></thead>
          <tbody>
            {quotations.map((q) => (
              <tr key={q.id}>
                <td>#{q.id}</td>
                <td>Event #{q.event_id}</td>
                <td>v{q.version}</td>
                <td><strong>₹{Number(q.total_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</strong></td>
                <td><span className={`pm-badge ${q.status === 'approved' || q.status === 'sent' ? 'veg' : 'warn'}`}>{q.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
