import { useRef } from 'react'
import { Sql } from './Sql'

type Props = {
  value: string
  disabled: boolean
  onChange: (value: string) => void
  label: string
}

export function CodeEditor({ value, disabled, onChange, label }: Props) {
  const shadow = useRef<HTMLPreElement>(null)

  return (
    <div className="code-editor">
      <pre ref={shadow} aria-hidden="true">
        <Sql code={value} />
        {'\n'}
      </pre>
      <textarea
        spellCheck={false}
        autoCapitalize="off"
        autoCorrect="off"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        onScroll={(event) => {
          if (shadow.current) shadow.current.scrollTop = event.currentTarget.scrollTop
        }}
        aria-label={label}
      />
    </div>
  )
}
