import { useEffect, useState } from 'react'

export type Route =
  | { page: 'chat'; id: string | null }
  | { page: 'map' }
  | { page: 'admin' }

export function readRoute(hash: string): Route {
  const [page, id] = hash.replace(/^#\/?/, '').split('/')
  if (page === 'map') return { page: 'map' }
  if (page === 'admin') return { page: 'admin' }
  return { page: 'chat', id: page === 'chat' && id ? id : null }
}

export function go(route: Route) {
  const hash =
    route.page === 'chat' ? (route.id ? `#/chat/${route.id}` : '#/') : `#/${route.page}`
  if (window.location.hash !== hash) window.location.hash = hash
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => readRoute(window.location.hash))
  useEffect(() => {
    const changed = () => setRoute(readRoute(window.location.hash))
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])
  return route
}
