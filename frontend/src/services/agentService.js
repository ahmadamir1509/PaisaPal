import api from './api.js'

// The browser only talks to the PaisaPal backend. Gemini is called by the server, never from here.

/**
 * Sends one message. Returns { conversation_id, reply, status, intent, tool_calls, data, model }.
 * status: completed | needs_clarification | awaiting_approval | failed | unsupported.
 * Re-sending with the same messageId never records the same expense twice.
 */
export const sendMessage = ({ message, conversationId, messageId }) =>
  api
    .post('/agent/chat', { message, conversation_id: conversationId, message_id: messageId }, { timeout: 120000 })
    .then((r) => r.data)

/** [{ conversation_id, title, turns, updated_at }] for this login session */
export const listConversations = () => api.get('/agent/conversations').then((r) => r.data)
/** { conversation_id, title, messages: [{ role, content, status }], open_approval } */
export const getConversation = (id) => api.get(`/agent/conversations/${id}`).then((r) => r.data)
export const deleteConversation = (id) => api.delete(`/agent/conversations/${id}`)

const KEY = 'paisapal_conversation'
export const savedConversationId = () => sessionStorage.getItem(KEY)
export const rememberConversationId = (id) => (id ? sessionStorage.setItem(KEY, id) : sessionStorage.removeItem(KEY))

/** 32 hex characters: matches the server's id rule. */
export function newId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID().replaceAll('-', '')
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 14)}`.padEnd(16, '0')
}
