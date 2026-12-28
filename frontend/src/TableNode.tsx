import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import type { MapTable } from './types'

export type TableNodeData = {
  table: MapTable
  linked: Set<string>
  state: 'normal' | 'selected' | 'near' | 'faded'
}

export type TableNodeType = Node<TableNodeData, 'table'>

export function TableNode({ data }: NodeProps<TableNodeType>) {
  const { table, linked, state } = data
  const keys = new Set(table.primary_key)
  return (
    <div className={`table-node ${state}`}>
      <div className="table-header">
        <span className="table-name">{table.name}</span>
        <span className="table-rows">{table.rows.toLocaleString()} rows</span>
      </div>
      <ul className="columns">
        {table.columns.map((column) => (
          <li key={column.name} className="column">
            <Handle type="target" position={Position.Left} id={`${column.name}-in`} />
            <span className="column-mark" title={markTitle(keys.has(column.name), linked.has(column.name))}>
              {keys.has(column.name) ? 'PK' : linked.has(column.name) ? 'FK' : ''}
            </span>
            <span className="column-name">{column.name}</span>
            <span className="column-type">{column.type.toLowerCase()}</span>
            <Handle type="source" position={Position.Right} id={`${column.name}-out`} />
          </li>
        ))}
      </ul>
    </div>
  )
}

function markTitle(isKey: boolean, isLink: boolean): string {
  if (isKey) return 'Primary key: each value names exactly one row'
  if (isLink) return 'Foreign key: each value points to a row in another table'
  return ''
}
