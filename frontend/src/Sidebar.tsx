import { useState } from 'react'
import { deleteSession, renameSession } from './api'
import { DotsIcon, Logo, MapIcon, NewChatIcon, ShieldIcon, SidebarIcon, SignOutIcon } from './icons'
import { groupByDate } from './dates'
import { go, type Route } from './route'
import type { SessionListItem, User } from './types'

type Props = {
  token: string
  user: User | null
  chats: SessionListItem[]
  route: Route
  open: boolean
  onToggle: () => void
  onChatsChanged: () => void
  onSignOut: () => void
}

export function Sidebar(props: Props) {
  const { user, chats, route, open, onToggle } = props
  const current = route.page === 'chat' ? route.id : null

  if (!open) {
    return (
      <div className="rail">
        <button className="icon-button" onClick={onToggle} aria-label="Open the sidebar">
          <SidebarIcon />
        </button>
        <button className="icon-button" onClick={() => go({ page: 'chat', id: null })}
          aria-label="New chat">
          <NewChatIcon />
        </button>
      </div>
    )
  }

  return (
    <nav className="sidebar" aria-label="Chats">
      <div className="sidebar-top">
        <button className="brand" onClick={() => go({ page: 'chat', id: null })}>
          <Logo />
          <span>QueryProof</span>
        </button>
        <button className="icon-button" onClick={onToggle} aria-label="Close the sidebar">
          <SidebarIcon />
        </button>
      </div>
      <button className="nav-item new-chat" onClick={() => go({ page: 'chat', id: null })}>
        <NewChatIcon /> New chat
      </button>
      <button
        className={`nav-item ${route.page === 'map' ? 'active' : ''}`}
        onClick={() => go({ page: 'map' })}
      >
        <MapIcon /> Database map
      </button>
      {user?.is_admin && (
        <button
          className={`nav-item ${route.page === 'admin' ? 'active' : ''}`}
          onClick={() => go({ page: 'admin' })}
        >
          <ShieldIcon /> Admin
        </button>
      )}
      <div className="chat-list">
        {chats.length === 0 && <p className="sidebar-empty">Your chats will show here.</p>}
        {groupByDate(chats).map(([label, items]) => (
          <section key={label}>
            <h2>{label}</h2>
            {items.map((chat) => (
              <ChatLink key={chat.id} {...props} chat={chat} active={chat.id === current} />
            ))}
          </section>
        ))}
      </div>
      <div className="account">
        <span className="avatar" aria-hidden="true">
          {(user?.full_name || user?.email || '?').slice(0, 1).toUpperCase()}
        </span>
        <span className="account-name">{user?.full_name || user?.email}</span>
        <button className="icon-button" onClick={props.onSignOut} aria-label="Sign out"
          title="Sign out">
          <SignOutIcon />
        </button>
      </div>
    </nav>
  )
}

function ChatLink({
  token,
  chat,
  active,
  onChatsChanged,
}: Props & { chat: SessionListItem; active: boolean }) {
  const [menu, setMenu] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(chat.title)
  const [problem, setProblem] = useState('')

  async function rename(event: React.FormEvent) {
    event.preventDefault()
    setEditing(false)
    if (!title.trim() || title === chat.title) return setTitle(chat.title)
    try {
      await renameSession(token, chat.id, title.trim())
      onChatsChanged()
    } catch (error) {
      setTitle(chat.title)
      setProblem((error as Error).message)
    }
  }

  async function remove() {
    if (!confirming) return setConfirming(true)
    setMenu(false)
    await deleteSession(token, chat.id)
    if (active) go({ page: 'chat', id: null })
    onChatsChanged()
  }

  if (editing) {
    return (
      <form onSubmit={rename} className="chat-link editing">
        <input
          autoFocus
          maxLength={60}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          onBlur={rename}
          onKeyDown={(event) => event.key === 'Escape' && (setTitle(chat.title), setEditing(false))}
        />
      </form>
    )
  }

  return (
    <div className={`chat-link ${active ? 'active' : ''}`} title={problem || chat.title}>
      <button className="chat-title" onClick={() => go({ page: 'chat', id: chat.id })}>
        {chat.title}
      </button>
      <button className="chat-menu-button" onClick={() => setMenu(!menu)} aria-label="Chat options">
        <DotsIcon size={16} />
      </button>
      {menu && (
        <div className="chat-menu" onMouseLeave={() => (setMenu(false), setConfirming(false))}>
          <button onClick={() => (setMenu(false), setEditing(true))}>Rename</button>
          <button className="danger" onClick={remove}>
            {confirming ? 'Delete for good?' : 'Delete'}
          </button>
        </div>
      )}
    </div>
  )
}
