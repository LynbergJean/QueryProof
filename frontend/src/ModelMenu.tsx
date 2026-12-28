import { useEffect, useRef, useState } from 'react'
import { CheckIcon, ChevronIcon } from './icons'
import type { ModelOption } from './types'

const AUTO: ModelOption = { id: 'auto', level: null, label: 'Picks a model for each question' }

function name(option: ModelOption) {
  if (option.id === 'auto') return 'Auto'
  return option.id
    .split('-')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

export function ModelMenu({
  models,
  value,
  onChange,
}: {
  models: ModelOption[]
  value: string
  onChange: (id: string) => void
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const options = models.length ? models : [AUTO]
  const current = options.find((option) => option.id === value) ?? options[0]

  useEffect(() => {
    if (!open) return
    const close = (event: MouseEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  return (
    <div className="model-menu" ref={box}>
      <button
        className="model-button"
        onClick={() => setOpen(!open)}
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        QueryProof <span className="model-current">{name(current)}</span>
        <ChevronIcon size={16} />
      </button>
      {open && (
        <ul className="model-list" role="listbox" aria-label="Model">
          {options.map((option) => (
            <li key={option.id}>
              <button
                role="option"
                aria-selected={option.id === current.id}
                className={option.id === current.id ? 'chosen' : ''}
                onClick={() => {
                  onChange(option.id)
                  setOpen(false)
                }}
              >
                <span className="model-name">{name(option)}</span>
                <span className="model-label">
                  {option.id === 'auto' ? AUTO.label : option.label}
                </span>
                {option.id === current.id && <CheckIcon size={16} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
