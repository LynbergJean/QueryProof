import { useCallback, useEffect, useState } from 'react'
import { AdminPage } from './AdminPage'
import { ApiError, getMe, listSessions } from './api'
import { ChatPage } from './ChatPage'
import { LoginPage } from './LoginPage'
import { MapPage } from './MapPage'
import { useRoute } from './route'
import { Sidebar } from './Sidebar'
import type { SessionListItem, User } from './types'

const TOKEN_KEY = 'queryproof-token'
const SIDEBAR_KEY = 'queryproof-sidebar'

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY))

  const signIn = useCallback((value: string) => {
    sessionStorage.setItem(TOKEN_KEY, value)
    setToken(value)
  }, [])

  const signOut = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY)
    setToken(null)
  }, [])

  return token ? <Shell token={token} onSignOut={signOut} /> : <LoginPage onSignedIn={signIn} />
}

function Shell({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const route = useRoute()
  const [user, setUser] = useState<User | null>(null)
  const [chats, setChats] = useState<SessionListItem[]>([])
  const [open, setOpen] = useState(() => localStorage.getItem(SIDEBAR_KEY) !== 'closed')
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
    localStorage.setItem(SIDEBAR_KEY, open ? 'closed' : 'open')
    setOpen(!open)
  }

  return (
    <div className="shell">
      <Sidebar
        token={token}
        user={user}
        chats={chats}
        route={route}
        open={open}
        onToggle={toggle}
        onChatsChanged={loadChats}
        onSignOut={onSignOut}
      />
      <div className="main">
        {route.page === 'map' ? (
          <MapPage token={token} onSignOut={onSignOut} />
        ) : route.page === 'admin' && user?.is_admin ? (
          <AdminPage token={token} onSignOut={onSignOut} />
        ) : route.page === 'admin' ? null : (
          <ChatPage
            key={chatKey}
            token={token}
            chatId={chatId}
            onStarted={(id) => setStarted({ id, key: chatKey })}
            onChatsChanged={loadChats}
            onSignOut={onSignOut}
          />
        )}
      </div>
    </div>
  )
}
