import { useCallback, useEffect, useState } from 'react'
import { AdminPage } from './AdminPage'
import { ApiError, getMe, listSessions } from './api'
import { AuthPage } from './AuthPage'
import { ChatPage } from './ChatPage'
import { Logo, MenuIcon, NewChatIcon } from './icons'
import { MapPage } from './MapPage'
import { go, useRoute } from './route'
import { Sidebar } from './Sidebar'
import { ThemeContext, useTheme } from './theme'
import type { SessionListItem, User } from './types'

const TOKEN_KEY = 'queryproof-token'
const SIDEBAR_KEY = 'queryproof-sidebar'
const PHONE = '(max-width: 760px)'

export default function App() {
  const theme = useTheme()
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY))

  const signIn = useCallback((value: string) => {
    sessionStorage.setItem(TOKEN_KEY, value)
    setToken(value)
  }, [])

  const signOut = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY)
    setToken(null)
  }, [])

  return (
    <ThemeContext.Provider value={theme}>
      {token ? <Shell token={token} onSignOut={signOut} /> : <AuthPage onSignedIn={signIn} />}
    </ThemeContext.Provider>
  )
}

function Shell({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const route = useRoute()
  const [user, setUser] = useState<User | null>(null)
  const [chats, setChats] = useState<SessionListItem[]>([])
  const [open, setOpen] = useState(
    () => !window.matchMedia(PHONE).matches && localStorage.getItem(SIDEBAR_KEY) !== 'closed',
  )
  const [started, setStarted] = useState<{ id: string; key: string } | null>(null)
  const chatId = route.page === 'chat' ? route.id : null
  const chatKey = chatId && started?.id === chatId ? started.key : (chatId ?? 'new')

  const loadChats = useCallback(() => {
    listSessions(token)
      .then(setChats)
      .catch((error: ApiError) => error.status === 401 && onSignOut())
  }, [token, onSignOut])

  useEffect(() => {
    getMe(token)
      .then(setUser)
      .catch((error: ApiError) => error.status === 401 && onSignOut())
    loadChats()
  }, [token, onSignOut, loadChats])

  function toggle() {
    if (!window.matchMedia(PHONE).matches) {
      localStorage.setItem(SIDEBAR_KEY, open ? 'closed' : 'open')
    }
    setOpen(!open)
  }

  function navigated() {
    if (window.matchMedia(PHONE).matches) setOpen(false)
  }

  return (
    <div className={`shell ${open ? 'sidebar-open' : 'sidebar-closed'}`}>
      <Sidebar
        token={token}
        user={user}
        chats={chats}
        route={route}
        open={open}
        onToggle={toggle}
        onNavigate={navigated}
        onChatsChanged={loadChats}
        onSignOut={onSignOut}
      />
      <div className="main">
        <header className="phone-bar">
          <button className="icon-button" onClick={toggle} aria-label="Open the sidebar">
            <MenuIcon />
          </button>
          <span className="phone-brand">
            <Logo size={22} /> QueryProof
          </span>
          <button
            className="icon-button"
            onClick={() => go({ page: 'chat', id: null })}
            aria-label="New chat"
          >
            <NewChatIcon />
          </button>
        </header>
        {route.page === 'map' ? (
          <MapPage token={token} onSignOut={onSignOut} />
        ) : route.page === 'admin' && user?.is_admin ? (
          <AdminPage token={token} onSignOut={onSignOut} />
        ) : route.page === 'admin' ? (
          <p className="empty">Only admins can open this page.</p>
        ) : (
          <ChatPage
            key={chatKey}
            token={token}
            chatId={chatId}
            user={user}
            onStarted={(id) => setStarted({ id, key: chatKey })}
            onChatsChanged={loadChats}
            onSignOut={onSignOut}
          />
        )}
      </div>
    </div>
  )
}
