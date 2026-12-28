import dagre from '@dagrejs/dagre'
import type { MapLink, MapTable } from './types'

export const NODE_WIDTH = 270
export const HEADER_HEIGHT = 52
export const ROW_HEIGHT = 24
const COLUMN_GAP = 60
const RANK_GAP = 200
const ROW_GAP = 30
const MAX_COLUMN_HEIGHT = 1400

export function nodeHeight(table: MapTable): number {
  return HEADER_HEIGHT + table.columns.length * ROW_HEIGHT + 8
}

export function placeTables(
  tables: MapTable[],
  links: MapLink[],
): Map<string, { x: number; y: number }> {
  const graph = new dagre.graphlib.Graph()
  graph.setGraph({ rankdir: 'LR', nodesep: 40, ranksep: 120 })
  graph.setDefaultEdgeLabel(() => ({}))
  for (const table of tables) {
    graph.setNode(table.name, { width: NODE_WIDTH, height: nodeHeight(table) })
  }
  for (const link of links) {
    graph.setEdge(link.from_table, link.to_table)
  }
  dagre.layout(graph)

  const ranks = new Map<number, MapTable[]>()
  for (const table of tables) {
    const rank = Math.round(graph.node(table.name).x)
    ranks.set(rank, [...(ranks.get(rank) ?? []), table])
  }

  const places = new Map<string, { x: number; y: number }>()
  let left = 0
  for (const rank of [...ranks.keys()].sort((a, b) => a - b)) {
    const column = ranks.get(rank)!.sort((a, b) => graph.node(a.name).y - graph.node(b.name).y)
    let index = 0
    let top = 0
    for (const table of column) {
      const height = nodeHeight(table)
      if (top > 0 && top + height > MAX_COLUMN_HEIGHT) {
        index += 1
        top = 0
      }
      places.set(table.name, { x: left + index * (NODE_WIDTH + COLUMN_GAP), y: top })
      top += height + ROW_GAP
    }
    left += (index + 1) * (NODE_WIDTH + COLUMN_GAP) + RANK_GAP
  }
  return places
}
