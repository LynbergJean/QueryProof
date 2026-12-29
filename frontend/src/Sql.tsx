const KEYWORDS = new Set(
  (
    'select from where and or not in is null as join left right inner outer full cross on ' +
    'group by order having limit fetch first next rows row only offset with union all ' +
    'distinct case when then else end between like asc desc over partition count sum avg ' +
    'min max round coalesce nvl extract date interval to_char to_date trunc cast exists'
  ).split(' '),
)

const TOKEN = /(--[^\n]*)|('(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_$#]*)|(\s+|.)/g

export function Sql({ code }: { code: string }) {
  const parts: React.ReactNode[] = []
  let index = 0
  for (const [text, comment, string, number, word] of code.matchAll(TOKEN)) {
    const kind = comment
      ? 'tok-comment'
      : string
        ? 'tok-string'
        : number
          ? 'tok-number'
          : word && KEYWORDS.has(word.toLowerCase())
            ? 'tok-keyword'
            : null
    parts.push(kind ? <span key={index} className={kind}>{text}</span> : text)
    index += 1
  }
  return <code className="sql">{parts}</code>
}
