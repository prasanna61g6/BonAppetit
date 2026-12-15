import React from 'react'

function formatCurrency(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—'
  return `₹${Number(val).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function FoodBadge({ foodType }) {
  const lower = (foodType || '').toLowerCase()
  const cls = lower.includes('non') ? 'nonveg' : lower.includes('veg') ? 'veg' : 'neutral'
  return <span className={`pm-badge ${cls}`}>{foodType || 'Unspecified'}</span>
}

export function DishCard({ dish }) {
  const name = dish.dish_name || dish.name
  const price = dish.price_per_serving
  return (
    <article className="pm-dish-card">
      <div className="pm-dish-img-wrap">
        {dish.image_url ? (
          <img className="pm-dish-img" src={dish.image_url} alt={name} />
        ) : (
          <div className="pm-dish-img-placeholder">No dish image uploaded</div>
        )}
      </div>
      <div className="pm-dish-body">
        <div className="pm-dish-head">
          <h4 className="pm-dish-name">{name}</h4>
          <span className="pm-dish-price">{formatCurrency(price)}</span>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          <FoodBadge foodType={dish.food_type} />
          {dish.category && <span className="pm-badge neutral">{dish.category}</span>}
          {dish.cuisine && <span className="pm-badge neutral">{dish.cuisine}</span>}
        </div>
        {dish.description && <p className="pm-dish-desc">{dish.description}</p>}
        {dish.reason && <p className="pm-dish-desc">{dish.reason}</p>}
      </div>
    </article>
  )
}

function MenuRecommendationBlock({ block }) {
  const packages = Array.isArray(block.data) ? block.data : []
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || 'Menu Recommendations'}</span>
        <span className="pm-badge neutral">{packages.length} package(s)</span>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {packages.map((pkg) => (
          <div
            key={pkg.package_id || pkg.package_name}
            style={{
              padding: 12,
              borderRadius: 10,
              background: 'var(--pm-cream-soft)',
              border: '1px solid var(--pm-border)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <strong style={{ color: 'var(--pm-brownie)' }}>{pkg.package_name}</strong>
              <span style={{ fontWeight: 700, color: 'var(--pm-coffee)' }}>
                {formatCurrency(pkg.price_per_person)} / person
                {pkg.total_cost !== undefined ? ` (${formatCurrency(pkg.total_cost)} total)` : ''}
              </span>
            </div>
            {pkg.description && <p className="pm-dish-desc" style={{ marginTop: 4 }}>{pkg.description}</p>}
            {pkg.reason && <p className="pm-dish-desc" style={{ marginTop: 4 }}>{pkg.reason}</p>}
            {Array.isArray(pkg.dish_details) && pkg.dish_details.length > 0 ? (
              <div className="pm-dish-grid" style={{ marginTop: 10 }}>
                {pkg.dish_details.map((d) => (
                  <DishCard key={d.dish_id || d.dish_name} dish={d} />
                ))}
              </div>
            ) : (
              Array.isArray(pkg.dishes) && (
                <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {pkg.dishes.map((name) => (
                    <span key={name} className="pm-badge neutral">{name}</span>
                  ))}
                </div>
              )
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

function CostBreakdownBlock({ block }) {
  const c = block.data || {}
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || 'Cost Breakdown'}</span>
        <span className={`pm-badge ${c.pricing_status === 'confirmed' ? 'veg' : 'warn'}`}>
          {c.pricing_status === 'confirmed' ? 'Confirmed' : 'Estimated'}
        </span>
      </div>
      <div className="pm-kv-grid">
        <div className="pm-kv-box">
          <div className="pm-kv-label">Food Cost</div>
          <div className="pm-kv-value">{formatCurrency(c.food_cost)}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Cost / Person</div>
          <div className="pm-kv-value">{formatCurrency(c.cost_per_person)}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Labour + Transport + Prep</div>
          <div className="pm-kv-value">
            {formatCurrency((c.labour_cost || 0) + (c.transport_cost || 0) + (c.preparation_cost || 0) + (c.additional_cost || 0))}
          </div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Discount / Tax</div>
          <div className="pm-kv-value">
            -{formatCurrency(c.discount_amount || 0)} / +{formatCurrency(c.tax_amount || 0)}
          </div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Total Amount</div>
          <div className="pm-kv-value">{formatCurrency(c.total_amount)}</div>
        </div>
      </div>
      {Array.isArray(c.assumptions) && c.assumptions.length > 0 && (
        <ul style={{ margin: '10px 0 0', paddingLeft: 18, fontSize: '0.8rem', color: 'var(--pm-coffee)' }}>
          {c.assumptions.map((a, idx) => (
            <li key={idx}>{a}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

function QuantitySummaryBlock({ block }) {
  const q = block.data || {}
  const items = q.items || []
  const missing = q.missing_rules || []
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || 'Food Quantity Summary'}</span>
        <span className={`pm-badge ${q.is_confirmed ? 'veg' : 'warn'}`}>
          {q.quantity_status === 'confirmed' ? 'Confirmed Kitchen Qty' : 'Estimated'}
        </span>
      </div>
      {items.length > 0 && (
        <table className="pm-table">
          <thead>
            <tr>
              <th>Dish</th>
              <th>Category</th>
              <th>Per Guest</th>
              <th>Total Estimated</th>
              <th>Rule Source</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr key={`${item.dish_name}-${idx}`}>
                <td><strong>{item.dish_name}</strong></td>
                <td>{item.category || '—'}</td>
                <td>{item.quantity_per_guest} {item.unit}</td>
                <td><strong>{item.estimated_quantity} {item.display_unit}</strong></td>
                <td>{item.rule_source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {missing.length > 0 && (
        <div style={{ marginTop: 10, padding: 10, borderRadius: 8, background: 'var(--pm-warn-bg)', fontSize: '0.83rem' }}>
          <strong>Missing serving rules:</strong>
          <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
            {missing.map((m, idx) => (
              <li key={idx}>{m.dish_name}: {m.reason}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function QuotationPreviewBlock({ block }) {
  const q = block.data || {}
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || `Quotation v${q.version}`}</span>
        <div style={{ display: 'flex', gap: 6 }}>
          <span className="pm-badge neutral">v{q.version}</span>
          <span className={`pm-badge ${q.status === 'approved' || q.status === 'sent' ? 'veg' : 'warn'}`}>
            {q.status}
          </span>
        </div>
      </div>
      <div className="pm-kv-grid">
        <div className="pm-kv-box">
          <div className="pm-kv-label">Event</div>
          <div className="pm-kv-value" style={{ fontSize: '0.92rem' }}>{q.event_name || `#${q.event_id}`}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Customer</div>
          <div className="pm-kv-value" style={{ fontSize: '0.92rem' }}>{q.customer_name || '—'}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Guests</div>
          <div className="pm-kv-value">{q.guest_count ?? '—'}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Per Person</div>
          <div className="pm-kv-value">{formatCurrency(q.per_person_cost)}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Total Amount</div>
          <div className="pm-kv-value">{formatCurrency(q.total_amount)}</div>
        </div>
      </div>
      {q.notes && <p className="pm-dish-desc" style={{ marginTop: 10 }}>Notes: {q.notes}</p>}
    </div>
  )
}

function EventSummaryBlock({ block }) {
  const ev = block.data || {}
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || ev.event_name}</span>
        <span className={`pm-badge ${ev.status === 'confirmed' ? 'veg' : 'warn'}`}>{ev.status}</span>
      </div>
      <div className="pm-kv-grid">
        <div className="pm-kv-box">
          <div className="pm-kv-label">Date & Time</div>
          <div className="pm-kv-value" style={{ fontSize: '0.9rem' }}>
            {ev.event_date} {ev.event_time || ''}
          </div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Location</div>
          <div className="pm-kv-value" style={{ fontSize: '0.9rem' }}>{ev.event_location}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Guests</div>
          <div className="pm-kv-value">{ev.guest_count}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Menu / Quantities</div>
          <div className="pm-kv-value" style={{ fontSize: '0.86rem' }}>
            {ev.menu_confirmed ? 'Menu Confirmed' : 'Menu Pending'} · {ev.quantities_confirmed ? 'Qty Confirmed' : 'Qty Est.'}
          </div>
        </div>
      </div>
    </div>
  )
}

function KitchenHandoverBlock({ block }) {
  const h = block.data || {}
  const menuList = (h.confirmed_menu && h.confirmed_menu.length > 0)
    ? h.confirmed_menu
    : (h.suggested_or_pending_menu || [])
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || `Kitchen Handover: ${h.event_name}`}</span>
        <span className={`pm-badge ${h.handover_status === 'confirmed' ? 'veg' : 'warn'}`}>
          {h.handover_status}
        </span>
      </div>
      <div className="pm-kv-grid" style={{ marginBottom: 12 }}>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Date / Location</div>
          <div className="pm-kv-value" style={{ fontSize: '0.88rem' }}>{h.event_date} · {h.event_location}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Guests / Classification</div>
          <div className="pm-kv-value" style={{ fontSize: '0.88rem' }}>{h.guest_count} · {h.food_classification}</div>
        </div>
        <div className="pm-kv-box">
          <div className="pm-kv-label">Dietary Restrictions</div>
          <div className="pm-kv-value" style={{ fontSize: '0.88rem' }}>{h.dietary_restrictions}</div>
        </div>
      </div>
      {menuList.length > 0 && (
        <div style={{ marginBottom: 10 }}>
          <strong style={{ fontSize: '0.86rem' }}>
            {h.menu_confirmed ? 'Confirmed Menu:' : 'Pending / Suggested Menu (Unconfirmed):'}
          </strong>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
            {menuList.map((d) => (
              <span key={d.dish_id || d.dish_name} className="pm-badge neutral">
                {d.dish_name} ({d.category})
              </span>
            ))}
          </div>
        </div>
      )}
      {Array.isArray(h.dish_quantities) && h.dish_quantities.length > 0 && (
        <table className="pm-table" style={{ marginTop: 8 }}>
          <thead>
            <tr>
              <th>Dish</th>
              <th>Quantity</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {h.dish_quantities.map((q, idx) => (
              <tr key={idx}>
                <td>{q.dish_name}</td>
                <td><strong>{q.estimated_quantity} {q.display_unit}</strong></td>
                <td>{h.quantity_status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {Array.isArray(h.missing_information) && h.missing_information.length > 0 && (
        <div style={{ marginTop: 10, padding: 10, borderRadius: 8, background: 'var(--pm-nonveg-bg)', color: 'var(--pm-nonveg)', fontSize: '0.82rem' }}>
          <strong>Missing / Required Confirmations:</strong>
          <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
            {h.missing_information.map((m, idx) => <li key={idx}>{m}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}

function BusinessInsightsBlock({ block }) {
  const d = block.data || {}
  const events = d.upcoming_events || d.events
  const enquiries = d.pending_enquiries
  const quotes = d.quotations_awaiting_approval
  return (
    <div className="pm-block-card">
      <div className="pm-block-title">
        <span>{block.title || 'Business Insights'}</span>
      </div>
      {d.counts && (
        <div className="pm-kv-grid" style={{ marginBottom: 12 }}>
          <div className="pm-kv-box"><div className="pm-kv-label">Upcoming Events (30d)</div><div className="pm-kv-value">{d.counts.upcoming_events_30d}</div></div>
          <div className="pm-kv-box"><div className="pm-kv-label">Pending Enquiries</div><div className="pm-kv-value">{d.counts.pending_enquiries}</div></div>
          <div className="pm-kv-box"><div className="pm-kv-label">Quotations Awaiting Approval</div><div className="pm-kv-value">{d.counts.quotations_awaiting_approval}</div></div>
          <div className="pm-kv-box"><div className="pm-kv-label">Total Customers</div><div className="pm-kv-value">{d.counts.total_customers}</div></div>
        </div>
      )}
      {Array.isArray(events) && events.length > 0 && (
        <table className="pm-table">
          <thead><tr><th>Event</th><th>Date</th><th>Guests</th><th>Status</th></tr></thead>
          <tbody>
            {events.map((ev) => (
              <tr key={ev.event_id}>
                <td><strong>{ev.event_name}</strong></td>
                <td>{ev.event_date}</td>
                <td>{ev.guest_count}</td>
                <td><span className="pm-badge neutral">{ev.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {Array.isArray(enquiries) && enquiries.length > 0 && (
        <table className="pm-table" style={{ marginTop: 10 }}>
          <thead><tr><th>Customer</th><th>Event Type</th><th>Date</th><th>Guests</th><th>Status</th></tr></thead>
          <tbody>
            {enquiries.map((enq) => (
              <tr key={enq.enquiry_id}>
                <td><strong>{enq.customer_name || `#${enq.customer_id}`}</strong></td>
                <td>{enq.event_type}</td>
                <td>{enq.event_date}</td>
                <td>{enq.guest_count}</td>
                <td><span className="pm-badge warn">{enq.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {Array.isArray(quotes) && quotes.length > 0 && (
        <table className="pm-table" style={{ marginTop: 10 }}>
          <thead><tr><th>Quotation</th><th>Event</th><th>Version</th><th>Total</th><th>Status</th></tr></thead>
          <tbody>
            {quotes.map((q) => (
              <tr key={q.quotation_id}>
                <td>#{q.quotation_id}</td>
                <td>{q.event_name || `Event #${q.event_id}`}</td>
                <td>v{q.version}</td>
                <td>{formatCurrency(q.total_amount)}</td>
                <td><span className="pm-badge warn">{q.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export function StructuredBlocks({ blocks }) {
  if (!Array.isArray(blocks) || blocks.length === 0) return null
  return (
    <div className="pm-blocks-stack">
      {blocks.map((block, idx) => {
        if (block.type === 'dish_recommendations') {
          const dishes = Array.isArray(block.data) ? block.data : []
          return (
            <div key={idx} className="pm-block-card">
              <div className="pm-block-title">
                <span>{block.title || 'Dish Recommendations'}</span>
                <span className="pm-badge neutral">{dishes.length} dish(es)</span>
              </div>
              <div className="pm-dish-grid">
                {dishes.map((d) => (
                  <DishCard key={d.dish_id || d.id || d.dish_name} dish={d} />
                ))}
              </div>
            </div>
          )
        }
        if (block.type === 'menu_recommendations') return <MenuRecommendationBlock key={idx} block={block} />
        if (block.type === 'cost_breakdown') return <CostBreakdownBlock key={idx} block={block} />
        if (block.type === 'quantity_summary') return <QuantitySummaryBlock key={idx} block={block} />
        if (block.type === 'quotation_preview') return <QuotationPreviewBlock key={idx} block={block} />
        if (block.type === 'event_summary') return <EventSummaryBlock key={idx} block={block} />
        if (block.type === 'kitchen_handover') return <KitchenHandoverBlock key={idx} block={block} />
        if (block.type === 'business_insights') return <BusinessInsightsBlock key={idx} block={block} />
        return null
      })}
    </div>
  )
}

export function ApprovalPromptCard({ approval, onDecision, disabled }) {
  if (!approval) return null
  return (
    <div className="pm-approval-card">
      <div className="pm-block-title" style={{ marginBottom: 6 }}>
        <span>Authorization Required</span>
        <span className="pm-badge warn">{approval.action_type}</span>
      </div>
      <p style={{ margin: 0, fontSize: '0.92rem' }}>{approval.summary}</p>
      <div className="pm-approval-actions">
        <button
          type="button"
          className="pm-btn-primary"
          disabled={disabled}
          onClick={() => onDecision(approval.approval_id, true)}
        >
          Approve & Execute
        </button>
        <button
          type="button"
          className="pm-btn-secondary"
          disabled={disabled}
          onClick={() => onDecision(approval.approval_id, false)}
        >
          Cancel
        </button>
      </div>
    </div>
  )
}
