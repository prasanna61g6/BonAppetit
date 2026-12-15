
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

async function request(path, options = {}) {
  const { headers, auth = true, ...rest } = options

  const token = auth
    ? localStorage.getItem('bon_apetite_token')
    : null

  const response = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(headers || {}),
    },
  })

  const contentType = response.headers.get('content-type') || ''
  const payload = contentType.includes('application/json')
    ? await response.json()
    : await response.text()

  if (!response.ok) {
    const detail =
      typeof payload === 'object' && payload !== null
        ? payload.detail?.message || payload.detail || JSON.stringify(payload)
        : payload

    throw new Error(detail || `Request failed with status ${response.status}`)
  }

  return payload
}

export const api = {
  // Authentication
  register: (data) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(data),
      auth: false,
    }),

  login: (data) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify(data),
      auth: false,
    }),

  verifyOwnerOtp: (data) =>
    request('/auth/verify-owner-otp', {
      method: 'POST',
      body: JSON.stringify(data),
      auth: false,
    }),

  getCurrentUser: (token) =>
    request('/auth/me', {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }),

  // Agent
  sendMessage: (message, conversationId) =>
    request('/agent/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
      }),
    }),

  approveAction: (conversationId, approvalId, approved, notes = null) =>
    request('/agent/approve', {
      method: 'POST',
      body: JSON.stringify({
        conversation_id: conversationId,
        approval_id: approvalId,
        approved,
        notes,
      }),
    }),

  listConversations: () => request('/agent/conversations'),

  getConversation: (conversationId) =>
    request(`/agent/conversations/${encodeURIComponent(conversationId)}`),

  deleteConversation: (conversationId) =>
    request(`/agent/conversations/${encodeURIComponent(conversationId)}`, {
      method: 'DELETE',
    }),

  // Business & Operations
  getBusinessSummary: () => request('/business/summary'),

  getDishes: () => request('/dishes'),

  createDish: (data) =>
    request('/dishes', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  getMenuPackages: () => request('/menu-packages'),

  getCustomers: () => request('/customers'),

  getEnquiries: () => request('/enquiries'),

  convertEnquiry: (enquiryId) =>
    request(`/enquiries/${enquiryId}/convert`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  getEvents: () => request('/events'),

  getQuotations: () => request('/quotations'),

  getKitchenHandover: (eventId) =>
    request(`/events/${eventId}/kitchen-handover`, {
      method: 'POST',
      body: JSON.stringify({
        save_record: false,
        final_confirm: false,
      }),
    }),
}
