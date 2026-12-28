import { useCallback, useState } from 'react'
import { LoginPage } from './LoginPage'
import { MapPage } from './MapPage'

const TOKEN_KEY = 'queryproof-token'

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

  return token ? <MapPage token={token} onSignOut={signOut} /> : <LoginPage onSignedIn={signIn} />
}
