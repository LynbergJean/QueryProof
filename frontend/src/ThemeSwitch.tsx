import { CheckIcon, MonitorIcon, MoonIcon, SunIcon } from './icons'
import { usePopover } from './popover'
import { useThemeContext, type Theme } from './theme'

const CHOICES: [Theme, string, typeof SunIcon][] = [
  ['light', 'Light', SunIcon],
  ['dark', 'Dark', MoonIcon],
  ['system', 'Match my computer', MonitorIcon],
]

export function ThemeSwitch() {
  const { theme, setTheme, dark } = useThemeContext()
  const { open, setOpen, box } = usePopover<HTMLDivElement>()
  const Current = theme === 'system' ? MonitorIcon : dark ? MoonIcon : SunIcon

  return (
    <div className="popover-anchor" ref={box}>
      <button
        className="icon-button"
        onClick={() => setOpen(!open)}
        aria-label="Theme"
        aria-haspopup="menu"
        aria-expanded={open}
        title="Theme"
      >
        <Current />
      </button>
      {open && (
        <div className="menu menu-right" role="menu">
          {CHOICES.map(([value, label, Icon]) => (
            <button
              key={value}
              role="menuitemradio"
              aria-checked={theme === value}
              className="menu-item"
              onClick={() => {
                setTheme(value)
                setOpen(false)
              }}
            >
              <Icon size={16} />
              <span>{label}</span>
              {theme === value && <CheckIcon size={16} />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function ThemeSegments() {
  const { theme, setTheme } = useThemeContext()
  return (
    <div className="segments" role="radiogroup" aria-label="Theme">
      {CHOICES.map(([value, label, Icon]) => (
        <button
          key={value}
          role="radio"
          aria-checked={theme === value}
          aria-label={label}
          title={label}
          onClick={() => setTheme(value)}
        >
          <Icon size={16} />
        </button>
      ))}
    </div>
  )
}
