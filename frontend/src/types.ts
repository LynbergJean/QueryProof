export type MapColumn = {
  name: string
  type: string
  nullable: boolean
}

export type MapTable = {
  name: string
  meaning: string
  rows: number
  primary_key: string[]
  columns: MapColumn[]
}

export type MapLink = {
  name: string
  from_table: string
  columns: string[]
  to_table: string
  to_columns: string[]
}

export type SchemaMap = {
  tables: MapTable[]
  links: MapLink[]
}
