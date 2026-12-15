
import React, { useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import { ApprovalPromptCard, StructuredBlocks } from './components/StructuredBlocks'
import {
  MenuStudioPanel,
  OperationsPanel,
  OverviewPanel
} from './components/WorkspacePanels'
import AuthPage from './components/AuthPage'
import './App.css'

const STARTER_PROMPTS = [
  'Show me all available vegetarian dishes.',
  'Recommend vegetarian starters for 100 guests.',
  'Calculate food quantities for 200 guests.',
  'Show me upcoming events.',
  "Summarize today's business activities.",
]

export function App() {
  const [activeTab, setActiveTab] = useState('agent')
  const [authToken, setAuthToken] = useState(
    () => localStorage.getItem('bon_apetite_token')
  )
  const [currentUser, setCurrentUser] = useState(null)
  const [authChecking, setAuthChecking] = useState(true)

  const [conversations, setConversations] = useState([])
  const [conversationId, setConversationId] = useState(null)
  const [messages, setMessages] = useState([])
  const [agentState, setAgentState] = useState({})
  const [pendingApproval, setPendingApproval] = useState(null)
  const [suggestedActions, setSuggestedActions] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const endRef = useRef(null)

  const isOwner = currentUser?.role === 'owner'

  // Verify an existing login session
  useEffect(() => {
    if (!authToken) {
      setAuthChecking(false)
      return
    }

    api.getCurrentUser(authToken)
      .then((user) => {
        setCurrentUser(user)
      })
      .catch(() => {
        localStorage.removeItem('bon_apetite_token')
        setAuthToken(null)
        setCurrentUser(null)
      })
      .finally(() => {
        setAuthChecking(false)
      })
  }, [])

  // Handle successful login
  const handleAuthenticated = async (token) => {
    localStorage.setItem('bon_apetite_token', token)
    setAuthToken(token)

    try {
      const user = await api.getCurrentUser(token)
      setCurrentUser(user)
    } catch (err) {
      localStorage.removeItem('bon_apetite_token')
      setAuthToken(null)
      setCurrentUser(null)
      throw err
    }
  }

  // Log out the current user
  const handleLogout = () => {
    localStorage.removeItem('bon_apetite_token')
    setAuthToken(null)
    setCurrentUser(null)
    setActiveTab('agent')
    setConversations([])
    setConversationId(null)
    setMessages([])
    setAgentState({})
    setPendingApproval(null)
    setSuggestedActions([])
    setInput('')
    setError('')
  }

  const refreshConversations = () => {
    api.listConversations()
      .then(setConversations)
      .catch(() => {})
  }

  // Load the correct workspace for each role
  useEffect(() => {
    if (!currentUser) return

    setConversationId(null)
    setMessages([])
    setAgentState({})
    setPendingApproval(null)
    setSuggestedActions([])
    setInput('')
    setError('')

    if (currentUser.role === 'owner') {
      setActiveTab('overview')
      setConversations([])
    } else {
      setActiveTab('agent')
      refreshConversations()
    }
  }, [currentUser])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, pendingApproval, loading])

  const startNewConversation = () => {
    setConversationId(null)
    setMessages([])
    setAgentState({})
    setPendingApproval(null)
    setSuggestedActions([])
    setError('')
  }

  const openConversation = async (id) => {
    if (isOwner) return

    setError('')

    try {
      const detail = await api.getConversation(id)
      setConversationId(detail.conversation_id)
      setMessages(detail.messages || [])
      setAgentState(detail.state || {})

      const pending = (detail.state?.pending_operations || [])[0] || null
      setPendingApproval(pending)

      setActiveTab('agent')
    } catch (err) {
      setError(err.message)
    }
  }

  const removeConversation = async (e, id) => {
    if (isOwner) return

    e.stopPropagation()

    try {
      await api.deleteConversation(id)

      if (conversationId === id) {
        startNewConversation()
      }

      refreshConversations()
    } catch (err) {
      setError(err.message)
    }
  }

  const sendMessageText = async (text) => {
    if (isOwner) return

    const trimmed = text.trim()

    if (!trimmed || loading) return

    setActiveTab('agent')
    setError('')
    setInput('')

    const optimisticUser = {
      role: 'user',
      content: trimmed
    }

    setMessages((prev) => [...prev, optimisticUser])
    setLoading(true)

    try {
      const res = await api.sendMessage(trimmed, conversationId)

      setConversationId(res.conversation_id)
      setAgentState(res.state || {})
      setPendingApproval(res.pending_approval || null)
      setSuggestedActions(res.suggested_actions || [])

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.reply,
          structured_blocks: res.structured_blocks || [],
          tools_used: res.tools_used || [],
        },
      ])

      refreshConversations()
    } catch (err) {
      setError(err.message || 'Unable to reach Bon Apetite backend.')
    } finally {
      setLoading(false)
    }
  }

  const handleApprovalDecision = async (approvalId, approved) => {
    if (isOwner || !conversationId || loading) return

    setLoading(true)
    setError('')

    try {
      const res = await api.approveAction(
        conversationId,
        approvalId,
        approved
      )

      setAgentState(res.state || {})
      setPendingApproval(res.pending_approval || null)
      setSuggestedActions(res.suggested_actions || [])

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.reply,
          structured_blocks: res.structured_blocks || [],
          tools_used: res.tools_used || [],
        },
      ])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  // Show loading screen
  if (authChecking) {
    return (
      <div className="auth-page">
        <p>Loading Bon Apetite...</p>
      </div>
    )
  }

  // Show login/register page
  if (!currentUser) {
    return (
      <AuthPage onAuthenticated={handleAuthenticated} />
    )
  }

  const contextPills = []

  if (agentState.event_requirements?.event_type) {
    contextPills.push(`Event: ${agentState.event_requirements.event_type}`)
  }

  if (agentState.guest_count) {
    contextPills.push(`Guests: ${agentState.guest_count}`)
  }

  if (agentState.food_preference) {
    contextPills.push(`Food: ${agentState.food_preference}`)
  }

  if (agentState.budget_per_person) {
    contextPills.push(`Budget: ₹${agentState.budget_per_person}/person`)
  } else if (agentState.budget) {
    contextPills.push(`Budget: ₹${agentState.budget}`)
  }

  return (
    <div className="pm-shell">
      <aside className="pm-sidebar">

        <div className="pm-brand">
          <h1 className="pm-brand-name">Bon Apetite</h1>
          <p className="pm-brand-tagline">
            For the Hands That Create, and the Hearts They Serve.
          </p>
        </div>

        <nav className="pm-nav" aria-label="Workspace navigation">

          {!isOwner && (
            <button
              type="button"
              className={`pm-nav-btn ${activeTab === 'agent' ? 'active' : ''}`}
              onClick={() => setActiveTab('agent')}
            >
              <span>Bon Apetite Agent</span>
            </button>
          )}

          {isOwner && (
            <button
              type="button"
              className={`pm-nav-btn ${activeTab === 'overview' ? 'active' : ''}`}
              onClick={() => setActiveTab('overview')}
            >
              <span>Business Overview</span>
            </button>
          )}

          <button
            type="button"
            className={`pm-nav-btn ${activeTab === 'menu' ? 'active' : ''}`}
            onClick={() => setActiveTab('menu')}
          >
            <span>Menu Studio</span>
          </button>

          {isOwner && (
            <button
              type="button"
              className={`pm-nav-btn ${activeTab === 'operations' ? 'active' : ''}`}
              onClick={() => setActiveTab('operations')}
            >
              <span>Events & Quotations</span>
            </button>
          )}

        </nav>

        {!isOwner && (
          <div className="pm-history-panel">
            <div className="pm-history-header">
              <span>Conversations</span>

              <button
                type="button"
                className="pm-new-chat-btn"
                onClick={startNewConversation}
              >
                + New
              </button>
            </div>

            <div className="pm-history-list">
              {conversations.map((c) => (
                <div
                  key={c.conversation_id}
                  role="button"
                  tabIndex={0}
                  className={`pm-history-item ${c.conversation_id === conversationId ? 'active' : ''}`}
                  onClick={() => openConversation(c.conversation_id)}
                  onKeyDown={(e) => e.key === 'Enter' && openConversation(c.conversation_id)}
                >
                  <span className="pm-history-title">
                    {c.title || 'Conversation'}
                  </span>

                  <button
                    type="button"
                    className="pm-history-del"
                    aria-label="Delete conversation"
                    onClick={(e) => removeConversation(e, c.conversation_id)}
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

      </aside>

      <main className="pm-main">

        <header className="pm-topbar">
          <h2 className="pm-topbar-title">
            {activeTab === 'agent' && 'Bon Apetite Agent'}
            {activeTab === 'overview' && 'Business Overview'}
            {activeTab === 'menu' && 'Menu Studio'}
            {activeTab === 'operations' && 'Events, Enquiries & Quotations'}
          </h2>

          <div className="pm-topbar-meta">

            {!isOwner && activeTab === 'agent' && messages.length > 0 && (
              <button
                type="button"
                className="pm-btn-secondary"
                onClick={startNewConversation}
              >
                Clear Conversation
              </button>
            )}

            <div className="pm-user-info">
              <span>{currentUser.email}</span>
              <span className="pm-user-role">{currentUser.role}</span>
            </div>

            <button
              type="button"
              className="pm-btn-secondary"
              onClick={handleLogout}
            >
              Sign Out
            </button>

          </div>
        </header>

        <section className="pm-content">

          {!isOwner && activeTab === 'agent' && (
            <div className="pm-agent-layout">

              {contextPills.length > 0 && (
                <div className="pm-state-strip">
                  <span>Active Context:</span>

                  {contextPills.map((pill) => (
                    <span key={pill} className="pm-state-pill">
                      {pill}
                    </span>
                  ))}
                </div>
              )}

              {error && (
                <div className="pm-error-banner">{error}</div>
              )}

              <div className="pm-messages">

                {messages.length === 0 && (
                  <div className="pm-empty-agent">
                    <h2>Bon Apetite</h2>

                    <p className="pm-tagline-inline">
                      For the Hands That Create, and the Hearts They Serve.
                    </p>

                    <p style={{
                      margin: 0,
                      color: 'var(--pm-coffee)',
                      fontSize: '0.92rem'
                    }}>
                      Ask about customer enquiries, vegetarian or custom category menus, food quantities,
                      catering cost breakdowns, versioned quotations, or confirmed kitchen handovers.
                    </p>

                    <div className="pm-quick-grid">
                      {STARTER_PROMPTS.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          className="pm-quick-card"
                          onClick={() => sendMessageText(prompt)}
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((msg, idx) => (
                  <div key={idx} className={`pm-msg-row ${msg.role}`}>

                    <div className={`pm-bubble ${msg.role}`}>
                      {msg.content}
                    </div>

                    {msg.role === 'assistant' && msg.tools_used?.length > 0 && (
                      <div className="pm-tools-badge-row">
                        {msg.tools_used.map((t) => (
                          <span key={t} className="pm-tool-tag">
                            {t}
                          </span>
                        ))}
                      </div>
                    )}

                    {msg.role === 'assistant' && (
                      <StructuredBlocks blocks={msg.structured_blocks} />
                    )}

                  </div>
                ))}

                {pendingApproval && (
                  <ApprovalPromptCard
                    approval={pendingApproval}
                    onDecision={handleApprovalDecision}
                    disabled={loading}
                  />
                )}

                {loading && (
                  <div className="pm-loading">
                    Bon Apetite Agent is working with your catering records...
                  </div>
                )}

                <div ref={endRef} />
              </div>

              {suggestedActions.length > 0 && !loading && (
                <div className="pm-suggestions-row">
                  {suggestedActions.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className="pm-suggestion-chip"
                      onClick={() => sendMessageText(s)}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}

              <form
                className="pm-composer"
                onSubmit={(e) => {
                  e.preventDefault()
                  sendMessageText(input)
                }}
              >
                <input
                  className="pm-input"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask Bon Apetite about enquiries, menus, quantities, costs, quotations, or kitchen handovers..."
                  disabled={loading}
                />

                <button
                  type="submit"
                  className="pm-btn-primary"
                  disabled={loading || !input.trim()}
                >
                  {loading ? 'Sending...' : 'Send'}
                </button>
              </form>

            </div>
          )}

          {isOwner && activeTab === 'overview' && (
            <OverviewPanel onAskAgent={sendMessageText} />
          )}

          <MenuStudioPanel
            onAskAgent={sendMessageText}
            isOwner={currentUser?.role === 'owner'}
          />

          {isOwner && activeTab === 'operations' && (
            <OperationsPanel onAskAgent={sendMessageText} />
          )}

        </section>
      </main>
    </div>
  )
}

export default App
