import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { MAX_MESSAGE_LENGTH, type ChatEntry } from '../api/chat'
import { useSession } from '../auth/session'
import { errorText, useChatEntries, useChatSessions, useSendMessage, useStartChat } from '../chat/chatQueries'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { Markdown } from '../components/Markdown'
import page from '../shell/page.module.css'
import styles from './ChatPage.module.css'

/** The current chat at /chat/:sessionId, or an empty one at /chat that is created on the first message. */
export function ChatPage() {
  // RequireAuth guarantees a session; this only covers the frame between clear and redirect.
  const userId = useSession()?.user.id
  const { sessionId } = useParams()
  const location = useLocation()
  if (!userId) return null
  // Keyed so each chat gets its own draft, and "New chat" always starts clean.
  return sessionId ? (
    <ExistingChat key={sessionId} userId={userId} sessionId={sessionId} />
  ) : (
    <NewChat key={location.key} userId={userId} />
  )
}

function NewChat({ userId }: { userId: string }) {
  const navigate = useNavigate()
  const start = useStartChat(userId)
  // This callback is skipped if the user has moved on to another chat, so it won't pull them back.
  const send = (message: string) => start.mutate(message, { onSuccess: (id) => void navigate(`/chat/${id}`) })
  const message = start.variables

  return (
    <ChatFrame title="New chat" composer={<Composer busy={start.isPending} onSend={send} />}>
      {message !== undefined && !start.isIdle ? (
        <Messages
          entries={[{ id: 'first', role: 'user', content: message }]}
          pending={!start.isError}
          error={start.error}
          onRetry={() => send(message)}
        />
      ) : (
        <div className={styles.welcome}>
          <p className={styles.welcomeTitle}>What would you like to know?</p>
          <p className={styles.welcomeText}>Ask a question about your documents.</p>
        </div>
      )}
    </ChatFrame>
  )
}

function ExistingChat({ userId, sessionId }: { userId: string; sessionId: string }) {
  const sessions = useChatSessions(userId)
  const entries = useChatEntries(userId, sessionId)
  const { send, pending, error } = useSendMessage(userId, sessionId)
  const title = sessions.data?.find((s) => s.id === sessionId)?.title || 'Chat'

  if (entries.data?.length === 0) {
    return (
      <Notice title="Chat not found">
        This chat doesn’t exist or isn’t yours. <Link to="/chat">Start a new chat</Link>.
      </Notice>
    )
  }
  if (entries.isError) {
    return (
      <Notice title="Couldn’t open this chat">
        {errorText(entries.error)}{' '}
        <Button type="button" variant="ghost" onClick={() => entries.refetch()} loading={entries.isFetching}>
          Try again
        </Button>
      </Notice>
    )
  }

  return (
    <ChatFrame
      title={title}
      composer={<Composer busy={pending || !entries.data} onSend={(message) => send({ message })} />}
    >
      {entries.data ? (
        <Messages
          entries={entries.data}
          pending={pending}
          error={error}
          onRetry={() => send({ message: entries.data.at(-1)!.content, isRetry: true })}
        />
      ) : (
        <div className={styles.welcome}>
          <p className={styles.welcomeText}>Loading chat…</p>
        </div>
      )}
    </ChatFrame>
  )
}

function ChatFrame({ title, composer, children }: { title: string; composer: ReactNode; children: ReactNode }) {
  return (
    <div className={styles.chat}>
      <title>{`${title} · rag-bot`}</title>
      <header className={styles.header}>
        <h1 className={styles.title}>{title}</h1>
      </header>
      {children}
      {composer}
    </div>
  )
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className={page.page}>
      <title>{`${title} · rag-bot`}</title>
      <div className={page.empty}>
        <span className={page.cardIcon}>
          <Icon name="chat" />
        </span>
        <h1 className={page.emptyTitle}>{title}</h1>
        <p className={page.emptyText}>{children}</p>
      </div>
    </div>
  )
}

function Messages({
  entries,
  pending,
  error,
  onRetry,
}: {
  entries: ChatEntry[]
  pending: boolean
  error: Error | null
  onRetry: () => void
}) {
  const scrollRef = useRef<HTMLDivElement>(null)
  // No answer and no request running: it failed now, or in an earlier visit.
  const unanswered = !pending && entries.at(-1)?.role === 'user'

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [entries.length, pending, unanswered])

  return (
    <div ref={scrollRef} className={styles.scroll} role="log" aria-label="Messages" tabIndex={0}>
      <ol className={styles.messages}>
        {entries.map((e) => (
          <li key={e.id} className={styles.message} data-role={e.role}>
            <span className={styles.srOnly}>{e.role === 'user' ? 'You:' : 'rag-bot:'}</span>
            {!e.content ? (
              <span className={styles.noAnswer}>{e.error ?? 'No answer was returned.'}</span>
            ) : e.role === 'assistant' ? (
              <Markdown>{e.content}</Markdown>
            ) : (
              e.content
            )}
          </li>
        ))}
      </ol>
      {pending && <p className={styles.thinking}>Thinking…</p>}
      {unanswered && (
        <div className={styles.error}>
          <Icon name="alert" />
          <span>{error ? errorText(error) : 'This message wasn’t answered.'}</span>
          <Button type="button" variant="ghost" onClick={onRetry}>
            <Icon name="retry" width={16} height={16} />
            Try again
          </Button>
        </div>
      )}
    </div>
  )
}

function Composer({ busy, onSend }: { busy: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const countId = useId()
  // Code points, which is how the server counts.
  const length = Array.from(text.trim()).length
  const tooLong = length > MAX_MESSAGE_LENGTH
  const canSend = !busy && length > 0 && !tooLong

  // Ready to type on opening a chat, except on touch where it would pop up the keyboard.
  useEffect(() => {
    if (window.matchMedia('(pointer: fine)').matches) inputRef.current?.focus()
  }, [])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!canSend) return
    setText('')
    onSend(text.trim())
    inputRef.current?.focus()
  }

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter while composing (IME) confirms the text rather than sending it.
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
    e.preventDefault()
    e.currentTarget.form?.requestSubmit()
  }

  return (
    <form className={styles.composer} onSubmit={submit}>
      <div className={styles.inputBox}>
        <textarea
          ref={inputRef}
          className={styles.input}
          rows={1}
          value={text}
          placeholder="Ask about your documents"
          aria-label="Message"
          aria-describedby={countId}
          aria-invalid={tooLong || undefined}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <Button type="submit" className={styles.send} disabled={!canSend} aria-label="Send message" title="Send">
          <Icon name="arrow" />
        </Button>
      </div>
      <p id={countId} className={styles.count} data-over={tooLong || undefined}>
        {length}/{MAX_MESSAGE_LENGTH} characters
      </p>
    </form>
  )
}
