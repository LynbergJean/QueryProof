import { useEffect, useMemo, useState } from 'react'
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type Edge,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { getMap, sendFeedback } from './api'
import { placeTables } from './layout'
import { TableNode, type TableNodeType } from './TableNode'
import { ThemeSwitch } from './ThemeSwitch'
import { useThemeContext } from './theme'
import type { MapLink, SchemaMap } from './types'

const nodeTypes = { table: TableNode }

type Props = { token: string; onSignOut: () => void }

export function MapPage(props: Props) {
  return (
    <ReactFlowProvider>
      <MapView {...props} />
    </ReactFlowProvider>
  )
}

function MapView({ token, onSignOut }: Props) {
  const { fitView } = useReactFlow()
  const { dark } = useThemeContext()
  const measured = useNodesInitialized()
  const [map, setMap] = useState<SchemaMap | null>(null)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const [search, setSearch] = useState('')

  useEffect(() => {
    getMap(token)
      .then(setMap)
      .catch((problem: Error & { status?: number }) => {
        if (problem.status === 401) onSignOut()
        else setError(problem.message)
      })
  }, [token, onSignOut])

  const places = useMemo(() => (map ? placeTables(map.tables, map.links) : new Map()), [map])

  const near = useMemo(() => {
    const tables = new Set<string>()
    if (!map || !selected) return tables
    for (const link of map.links) {
      if (link.from_table === selected) tables.add(link.to_table)
      if (link.to_table === selected) tables.add(link.from_table)
    }
    return tables
  }, [map, selected])

  useEffect(() => {
    if (!measured) return
    const focus = selected ? [selected, ...near] : map?.tables.map((table) => table.name) ?? []
    fitView({ nodes: focus.map((id) => ({ id })), duration: 400, padding: 0.15 })
  }, [measured, selected, near, map, fitView])

  const nodes: TableNodeType[] = useMemo(() => {
    if (!map) return []
    const query = search.trim().toLowerCase()
    return map.tables.map((table) => {
      const matches =
        !query ||
        table.name.includes(query) ||
        table.columns.some((column) => column.name.includes(query))
      let state: TableNodeType['data']['state'] = 'normal'
      if (selected === table.name) state = 'selected'
      else if (selected && near.has(table.name)) state = 'near'
      else if (selected || !matches) state = 'faded'
      return {
        id: table.name,
        type: 'table',
        position: places.get(table.name) ?? { x: 0, y: 0 },
        data: { table, linked: linkedColumns(map.links, table.name), state },
      }
    })
  }, [map, places, selected, near, search])

  const edges: Edge[] = useMemo(() => {
    if (!map) return []
    return map.links.flatMap((link) =>
      link.columns.map((column, index) => {
        const lit = selected === link.from_table || selected === link.to_table
        return {
          id: `${link.name}-${column}`,
          source: link.from_table,
          sourceHandle: `${column}-out`,
          target: link.to_table,
          targetHandle: `${link.to_columns[index]}-in`,
          markerEnd: { type: MarkerType.ArrowClosed },
          className: selected ? (lit ? 'edge-lit' : 'edge-faded') : undefined,
          animated: lit,
        }
      }),
    )
  }, [map, selected])

  const table = map?.tables.find((candidate) => candidate.name === selected) ?? null

  return (
    <div className="map-page">
      <header className="top-bar">
        <strong>Database map</strong>
        <span className="subtitle">How your tables connect</span>
        <input
          className="search"
          placeholder="Find a table or column"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <ThemeSwitch />
      </header>
      {error && <p className="error">{error}</p>}
      {map && map.tables.length === 0 && (
        <p className="empty">You don't have any tables yet. Ask an admin for access.</p>
      )}
      <div className="map-body">
        <ReactFlow
          className={dark ? 'dark' : undefined}
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodeClick={(_, node) => setSelected(node.id === selected ? null : node.id)}
          onPaneClick={() => setSelected(null)}
          nodesConnectable={false}
          fitView
          minZoom={0.1}
        >
          <Background />
          <Controls showInteractive={false} />
          {nodes.length > 8 && <MiniMap pannable zoomable />}
        </ReactFlow>
        {table && map && (
          <TablePanel
            key={table.name}
            token={token}
            table={table}
            links={map.links}
            onClose={() => setSelected(null)}
          />
        )}
      </div>
    </div>
  )
}

function linkedColumns(links: MapLink[], table: string): Set<string> {
  return new Set(links.filter((link) => link.from_table === table).flatMap((link) => link.columns))
}

function TablePanel({
  token,
  table,
  links,
  onClose,
}: {
  token: string
  table: SchemaMap['tables'][number]
  links: MapLink[]
  onClose: () => void
}) {
  const [column, setColumn] = useState('')
  const [message, setMessage] = useState('')
  const [sent, setSent] = useState('')
  const [problem, setProblem] = useState('')
  const outgoing = links.filter((link) => link.from_table === table.name)
  const incoming = links.filter((link) => link.to_table === table.name)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      await sendFeedback(token, { table: table.name, column: column || null, message })
      setSent('Thanks. An admin will review it.')
      setMessage('')
    } catch (error) {
      setProblem((error as Error).message)
    }
  }

  return (
    <aside className="panel">
      <button className="close" onClick={onClose} aria-label="Close">
        ×
      </button>
      <h2>{table.name}</h2>
      <p>{table.meaning}</p>
      <p className="muted">
        {table.rows.toLocaleString()} rows ·{' '}
        {table.primary_key.length
          ? `key: ${table.primary_key.join(', ')}`
          : 'no primary key: rows aren\u2019t named by one column'}
      </p>
      {outgoing.length > 0 && (
        <>
          <h3>Points to</h3>
          <ul>
            {outgoing.map((link) => (
              <li key={link.name}>
                {link.columns.join(', ')} → {link.to_table}.{link.to_columns.join(', ')}
              </li>
            ))}
          </ul>
        </>
      )}
      {incoming.length > 0 && (
        <>
          <h3>Pointed to by</h3>
          <ul>
            {incoming.map((link) => (
              <li key={link.name}>
                {link.from_table}.{link.columns.join(', ')}
              </li>
            ))}
          </ul>
        </>
      )}
      <h3>Something look wrong?</h3>
      <form onSubmit={submit} className="feedback">
        <select value={column} onChange={(event) => setColumn(event.target.value)}>
          <option value="">The whole table</option>
          {table.columns.map((option) => (
            <option key={option.name} value={option.name}>
              {option.name}
            </option>
          ))}
        </select>
        <textarea
          required
          maxLength={1000}
          placeholder="What's wrong?"
          value={message}
          onChange={(event) => setMessage(event.target.value)}
        />
        <button type="submit" className="primary" disabled={!message.trim()}>
          Send to an admin
        </button>
        {sent && <p className="ok">{sent}</p>}
        {problem && <p className="error">{problem}</p>}
      </form>
    </aside>
  )
}
