import { createContext, useContext, useEffect, useState } from 'react'

export type Theme = 'system' | 'light' | 'dark'

const KEY = 'queryproof-theme'

export function savedTheme(): Theme {
  const value = localStorage.getItem(KEY)
  return value === 'light' || value === 'dark' ? value : 'system'
}

function prefersDark() {
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(savedTheme)
  const [systemDark, setSystemDark] = useState(prefersDark)

  useEffect(() => {
    const query = window.matchMedia('(prefers-color-scheme: dark)')
    const changed = () => setSystemDark(query.matches)
    query.addEventListener('change', changed)
    return () => query.removeEventListener('change', changed)
  }, [])

  useEffect(() => {
    if (theme === 'system') {
      delete document.documentElement.dataset.theme
      localStorage.removeItem(KEY)
    } else {
      document.documentElement.dataset.theme = theme
      localStorage.setItem(KEY, theme)
    }
  }, [theme])

  const dark = theme === 'dark' || (theme === 'system' && systemDark)
  return { theme, setTheme, dark }
}

export type ThemeState = ReturnType<typeof useTheme>

export const ThemeContext = createContext<ThemeState | null>(null)

export function useThemeContext(): ThemeState {
  const state = useContext(ThemeContext)
  if (!state) throw new Error('useThemeContext needs a ThemeContext provider.')
  return state
}
