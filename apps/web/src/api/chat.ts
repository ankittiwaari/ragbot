/**
 * Chat API: the generated endpoints, unwrapped from their `{ data, error, message }` envelope.
 * Rejects with ApiError on non-2xx (the generated client resolves) and TypeError when the network fails.
 */
import { ApiError } from './documents'
import { chatResponse, getChat, listChats } from './generated'
import type { ChatAnswer, SessionItem } from './generated/model'

/**
 * One row of GET /api/v1/chat/{session_id}, limited to what the UI uses.
 * Hand-written because that endpoint declares no response model, so orval types it as `unknown`.
 */
export interface ChatEntry {
  id: string
  role: 'user' | 'assistant'
  content: string
  /** Why the model failed, on assistant rows. */
  error?: string | null
}

/** Keep in sync with the backend's ChatMessage. */
export const MAX_MESSAGE_LENGTH = 100

function errorFor(status: number, fallback: string): ApiError {
  return new ApiError(status, status === 401 ? 'Your session has ended. Please log in again.' : fallback)
}

export async function listChatSessions(signal?: AbortSignal): Promise<SessionItem[]> {
  const res = await listChats({ signal })
  // Only 200 is declared in the OpenAPI spec, but errors resolve here too.
  const status: number = res.status
  if (status !== 200) throw errorFor(status, 'Couldn’t load your chats.')
  return res.data.data
}

/** A session's messages, oldest first. Empty when the session doesn't exist or belongs to someone else. */
export async function getChatEntries(sessionId: string, signal?: AbortSignal): Promise<ChatEntry[]> {
  const res = await getChat(sessionId, { signal })
  const status: number = res.status
  if (status === 422) return [] // not a valid id
  if (status !== 200) throw errorFor(status, 'Couldn’t load this chat.')
  return (res.data as { data: ChatEntry[] }).data
}

/** Sends a message and resolves with the answer and its session. Without a `sessionId` the server starts a new one. */
export async function sendChatMessage(message: string, sessionId?: string): Promise<ChatAnswer> {
  const res = await chatResponse({ message }, { session_id: sessionId })
  if (res.status !== 200) throw errorFor(res.status, 'Something went wrong while getting an answer.')
  if (!res.data.data.text.trim()) throw new ApiError(200, 'The model returned an empty answer.')
  return res.data.data
}
