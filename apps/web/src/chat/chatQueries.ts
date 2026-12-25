import { useMutation, useMutationState, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { getChatEntries, listChatSessions, sendChatMessage, type ChatEntry } from '../api/chat'
import { ApiError } from '../api/documents'
import { getGetChatQueryKey, getListChatsQueryKey } from '../api/generated'
import type { SessionItem } from '../api/generated/model'

// Keys include the user so that logging in as someone else in the same tab never shows cached chats.
const sessionsKey = (userId: string) => [...getListChatsQueryKey(), userId]
const entriesKey = (userId: string, sessionId: string) => [...getGetChatQueryKey(sessionId), userId]
const sendKey = (sessionId: string) => ['sendChatMessage', sessionId]

/** A 4xx won't fix itself on retry. */
const retry = (count: number, err: Error) => !(err instanceof ApiError && err.status < 500) && count < 2

const entry = (role: ChatEntry['role'], content: string): ChatEntry => ({ id: crypto.randomUUID(), role, content })

export function errorText(err: Error): string {
  return err instanceof ApiError ? err.message : 'Couldn’t reach the server. Check your connection and try again.'
}

export function useChatSessions(userId: string) {
  return useQuery({
    queryKey: sessionsKey(userId),
    queryFn: ({ signal }) => listChatSessions(signal),
    retry,
  })
}

export function useChatEntries(userId: string, sessionId: string) {
  return useQuery({
    queryKey: entriesKey(userId, sessionId),
    queryFn: ({ signal }) => getChatEntries(sessionId, signal),
    retry,
    // Sending updates the cache itself. A background refetch could drop a message that's still being answered.
    staleTime: Infinity,
  })
}

/**
 * Sends to an existing session. The request's state is read from the mutation cache, so it's still there
 * after switching to another chat and back.
 */
export function useSendMessage(userId: string, sessionId: string) {
  const queryClient = useQueryClient()
  const append = (e: ChatEntry) =>
    queryClient.setQueryData<ChatEntry[]>(entriesKey(userId, sessionId), (old) => [...(old ?? []), e])

  const { mutate } = useMutation({
    mutationKey: sendKey(sessionId),
    mutationFn: ({ message }: { message: string; isRetry?: boolean }) => sendChatMessage(message, sessionId),
    // On a retry the message is already in the list.
    onMutate: ({ message, isRetry }) => {
      if (!isRetry) append(entry('user', message))
    },
    onSuccess: ({ text }) => {
      append(entry('assistant', text))
    },
  })
  const latest = useMutationState({
    filters: { mutationKey: sendKey(sessionId), exact: true },
    select: (m) => ({ pending: m.state.status === 'pending', error: m.state.error }),
  }).at(-1)

  return { send: mutate, pending: latest?.pending ?? false, error: latest?.error ?? null }
}

/**
 * Sends the first message of a new chat. Resolves with the new session's id, also when the session was
 * created but answering failed: it then holds the unanswered message, which can be retried there.
 */
export function useStartChat(userId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (message: string): Promise<string> => {
      const known = queryClient.getQueryData<SessionItem[]>(sessionsKey(userId)) ?? []
      try {
        const { text, session_id } = await sendChatMessage(message)
        queryClient.setQueryData(entriesKey(userId, session_id), [entry('user', message), entry('assistant', text)])
        await queryClient.invalidateQueries({ queryKey: sessionsKey(userId) })
        return session_id
      } catch (err) {
        const id = await findCreatedSession(queryClient, userId, known, message).catch(() => undefined)
        if (id) return id
        throw err
      }
    },
  })
}

/** An error response doesn't say whether a session was created, so look for a new one titled with the message. */
async function findCreatedSession(
  queryClient: QueryClient,
  userId: string,
  known: SessionItem[],
  message: string,
): Promise<string | undefined> {
  const sessions = await queryClient.fetchQuery({
    queryKey: sessionsKey(userId),
    queryFn: ({ signal }) => listChatSessions(signal),
  })
  const knownIds = new Set(known.map((s) => s.id))
  return sessions.find((s) => !knownIds.has(s.id) && s.title === message)?.id
}
