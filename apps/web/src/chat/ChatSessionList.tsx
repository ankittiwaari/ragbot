import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router'
import { Icon } from '../components/Icon'
import styles from './ChatSessionList.module.css'
import { errorText, useChatSessions } from './chatQueries'

/** Past chats, shown in the shell's sidebar while the user is in the chat section. */
export function ChatSessionList({ userId, onNavigate }: { userId: string; onNavigate: () => void }) {
  const sessions = useChatSessions(userId)

  let content: ReactNode
  if (sessions.isPending) {
    content = <p className={styles.note}>Loading…</p>
  } else if (!sessions.data) {
    content = (
      <p className={styles.note} role="alert">
        {errorText(sessions.error)}{' '}
        <button type="button" className={styles.retry} onClick={() => sessions.refetch()}>
          Try again
        </button>
      </p>
    )
  } else if (!sessions.data.length) {
    content = <p className={styles.note}>No chats yet</p>
  } else {
    content = (
      <ul className={styles.list}>
        {sessions.data.map((s) => {
          const title = s.title || 'Untitled chat'
          return (
            <li key={s.id}>
              <NavLink
                to={`/chat/${s.id}`}
                title={title}
                onClick={onNavigate}
                className={({ isActive }) => [styles.session, isActive && styles.active].filter(Boolean).join(' ')}
              >
                {title}
              </NavLink>
            </li>
          )
        })}
      </ul>
    )
  }

  return (
    <nav className={styles.sessions} aria-label="Chats">
      <Link to="/chat" className={styles.newChat} onClick={onNavigate}>
        <Icon name="plus" />
        New chat
      </Link>
      <h2 className={styles.heading}>Past chats</h2>
      {content}
    </nav>
  )
}
