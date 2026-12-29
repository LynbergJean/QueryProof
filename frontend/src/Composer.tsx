import { useEffect, useRef, useState } from 'react'
import { SendIcon } from './icons'

const MAX_LENGTH = 500

type Props = { busy: boolean; autoRun: boolean; onSend: (text: string) => void }

export function Composer({ busy, autoRun, onSend }: Props) {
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

  const left = MAX_LENGTH - text.length

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
      onClick={() => box.current?.focus()}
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
      <div className="composer-row">
        <span className={`mode ${autoRun ? 'mode-auto' : ''}`}>
          {autoRun ? 'Queries run automatically' : 'You check each query first'}
        </span>
        {left < 100 && <span className={`count ${left < 20 ? 'low' : ''}`}>{left}</span>}
        <button type="submit" className="send" disabled={busy || !text.trim()} aria-label="Send">
          <SendIcon size={18} />
        </button>
      </div>
    </form>
  )
}
