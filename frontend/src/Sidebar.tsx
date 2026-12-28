import { useState } from 'react'
import { deleteSession, renameSession } from './api'
import { groupByDate } from './dates'
import {
  DotsIcon,
  Logo,
  MapIcon,
  NewChatIcon,
  SearchIcon,
  ShieldIcon,
  SidebarIcon,
  SignOutIcon,
} from './icons'
import { usePopover } from './popover'
import { go, type Route } from './route'
import { ThemeSegments } from './ThemeSwitch'
import type { SessionListItem, User } from './types'

type Props = {
  token: string
  user: User | null
  chats: SessionListItem[]
  route: Route
  open: boolean
  onToggle: () => void
  onNavigate: () => void
  onChatsChanged: () => void
  onSignOut: () => void
}

export function Sidebar(props: Props) {
  const { user, chats, route, open, onToggle, onNavigate } = props
  const [query, setQuery] = useState('')
  const current = route.page === 'chat' ? route.id : null
  const wanted = query.trim().toLowerCase()
  const shown = wanted ? chats.filter((chat) => chat.title.toLowerCase().includes(wanted)) : chats

  function visit(next: Route) {
    go(next)
    onNavigate()
  }

  return (
    <>
      <div className="rail">
        <button className="icon-button" onClick={onToggle} aria-label="Open the sidebar"
          title="Open the sidebar">
          <SidebarIcon />
        </button>
        <button className="icon-button" onClick={() => visit({ page: 'chat', id: null })}
          aria-label="New chat" title="New chat">
          <NewChatIcon />
        </button>
        <button className="icon-button" onClick={() => visit({ page: 'map' })}
          aria-label="Database map" title="Database map">
          <MapIcon />
        </button>
      </div>
      {open && <div className="backdrop" onClick={onToggle} aria-hidden="true" />}
      <nav className={`sidebar ${open ? 'open' : ''}`} aria-label="Chats">
        <div className="sidebar-top">
          <button className="brand" onClick={() => visit({ page: 'chat', id: null })}>
            <Logo size={24} />
            <span>QueryProof</span>
          </button>
          <button className="icon-button" onClick={onToggle} aria-label="Close the sidebar"
            title="Close the sidebar">
            <SidebarIcon />
          </button>
        </div>

        <button className="nav-item" onClick={() => visit({ page: 'chat', id: null })}>
          <NewChatIcon size={17} /> New chat
        </button>
        <label className="chat-search">
          <SearchIcon size={16} />
          <input
            type="search"
            placeholder="Search chats"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label="Search chats"
          />
        </label>
        <button
          className={`nav-item ${route.page === 'map' ? 'active' : ''}`}
          onClick={() => visit({ page: 'map' })}
        >
          <MapIcon size={17} /> Database map
        </button>
        {user?.is_admin && (
          <button
            className={`nav-item ${route.page === 'admin' ? 'active' : ''}`}
            onClick={() => visit({ page: 'admin' })}
          >
            <ShieldIcon size={17} /> Admin
          </button>
        )}

        <div className="chat-list">
          {chats.length === 0 && (
            <p className="sidebar-empty">Your chats appear here after your first question.</p>
          )}
          {chats.length > 0 && shown.length === 0 && (
            <p className="sidebar-empty">No chat titles match “{query.trim()}”.</p>
          )}
          {groupByDate(shown).map(([label, items]) => (
            <section key={label}>
              <h2>{label}</h2>
              {items.map((chat) => (
                <ChatLink
                  key={chat.id}
                  {...props}
                  chat={chat}
                  active={chat.id === current}
                  onOpen={() => visit({ page: 'chat', id: chat.id })}
                />
              ))}
            </section>
          ))}
        </div>

        <Account user={user} onSignOut={props.onSignOut} />
      </nav>
    </>
  )
}

function Account({ user, onSignOut }: { user: User | null; onSignOut: () => void }) {
  const { open, setOpen, box } = usePopover<HTMLDivElement>()
  const name = user?.full_name || user?.email || ''
  return (
    <div className="account popover-anchor" ref={box}>
      {open && (
        <div className="menu menu-up" role="menu">
          <p className="menu-email">{user?.email}</p>
          <div className="menu-row">
            <span>Theme</span>
            <ThemeSegments />
          </div>
          <hr />
          <button className="menu-item" role="menuitem" onClick={onSignOut}>
            <SignOutIcon size={16} /> <span>Sign out</span>
          </button>
        </div>
      )}
      <button
        className="account-button"
        onClick={() => setOpen(!open)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <span className="avatar" aria-hidden="true">
          {(name || '?').slice(0, 1).toUpperCase()}
        </span>
        <span className="account-name">
          <span>{name}</span>
          {user?.is_admin && <small>Admin</small>}
        </span>
      </button>
    </div>
  )
}

function ChatLink({
  token,
  chat,
  active,
  onOpen,
  onChatsChanged,
}: Props & { chat: SessionListItem; active: boolean; onOpen: () => void }) {
  const { open, setOpen, box } = usePopover<HTMLDivElement>()
  const [confirming, setConfirming] = useState(false)
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(chat.title)

  async function rename(event?: React.FormEvent) {
    event?.preventDefault()
    setEditing(false)
    const next = title.trim()
    if (!next || next === chat.title) return setTitle(chat.title)
    try {
      await renameSession(token, chat.id, next)
      onChatsChanged()
    } catch {
      setTitle(chat.title)
    }
  }

  async function remove() {
    if (!confirming) return setConfirming(true)
    setOpen(false)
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
          onBlur={() => rename()}
          onKeyDown={(event) => {
            if (event.key === 'Escape') {
              setTitle(chat.title)
              setEditing(false)
            }
          }}
          aria-label="Chat name"
        />
      </form>
    )
  }

  return (
    <div className={`chat-link ${active ? 'active' : ''} ${open ? 'menu-open' : ''}`} ref={box}>
      <button className="chat-title" onClick={onOpen} title={chat.title}>
        {chat.title}
      </button>
      <button
        className="chat-menu-button"
        onClick={() => {
          setOpen(!open)
          setConfirming(false)
        }}
        aria-label={`Options for ${chat.title}`}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <DotsIcon size={16} />
      </button>
      {open && (
        <div className="menu chat-menu" role="menu">
          <button
            className="menu-item"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              setEditing(true)
            }}
          >
            <span>Rename</span>
          </button>
          <button className="menu-item danger" role="menuitem" onClick={remove}>
            <span>{confirming ? 'Click again to delete' : 'Delete'}</span>
          </button>
        </div>
      )}
    </div>
  )
}
