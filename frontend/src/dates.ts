import type { SessionListItem } from './types'

const DAY = 24 * 60 * 60 * 1000

export function groupByDate(chats: SessionListItem[], now = new Date()) {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const groups: [string, SessionListItem[]][] = [
    ['Today', []],
    ['Yesterday', []],
    ['Previous 7 days', []],
    ['Older', []],
  ]
  for (const chat of chats) {
    const at = new Date(chat.updated_at).getTime()
    const index = at >= today ? 0 : at >= today - DAY ? 1 : at >= today - 7 * DAY ? 2 : 3
    groups[index][1].push(chat)
  }
  return groups.filter(([, items]) => items.length > 0)
}
