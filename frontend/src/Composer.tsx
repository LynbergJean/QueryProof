import { useEffect, useRef, useState } from 'react'
import { SendIcon } from './icons'

const MAX_LENGTH = 500

export function Composer({ busy, onSend }: { busy: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('')
  const box = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const area = box.current
    if (!area) return
    area.style.height = 'auto'
    area.style.height = `${Math.min(area.scrollHeight, 220)}px`
  }, [text])

  function submit() {
    const question = text.trim()
    if (!question || busy) return
    onSend(question)
    setText('')
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <textarea
        ref={box}
        rows={1}
        autoFocus
        maxLength={MAX_LENGTH}
        placeholder="Ask about flights, airlines, airports or fares"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            submit()
          }
        }}
        aria-label="Your question"
      />
      {text.length > MAX_LENGTH - 100 && (
        <span className="count">{MAX_LENGTH - text.length}</span>
      )}
      <button type="submit" className="send" disabled={busy || !text.trim()} aria-label="Send">
        <SendIcon />
      </button>
    </form>
  )
}
