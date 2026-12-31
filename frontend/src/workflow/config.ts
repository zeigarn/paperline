/**
 * Settings of the node types, as the backend defines them in `domain/node_types.py`. The server
 * checks every graph, so these types only have to be right enough for the forms.
 */
export interface Ref {
  $ref: string
}
export type ScalarValue = string | number | boolean | null

export interface InputField {
  key: string
  label: string
  type?: 'text' | 'decimal' | 'date' | 'boolean'
  required?: boolean
  multiline?: boolean
  example?: string
}

export interface ExtractField {
  key: string
  description?: string
  type?: 'text' | 'decimal' | 'date' | 'boolean' | 'choice' | 'list'
  choices?: string[]
  columns?: { key: string; description?: string; type?: 'text' | 'decimal' | 'date' | 'boolean' }[]
}

export interface Label {
  name: string
  description?: string
}

export interface Condition {
  field: Ref
  operator: string
  value?: ScalarValue
}

export interface Case {
  name: string
  label: string
  match?: 'all' | 'any'
  conditions: Condition[]
}

export interface Rule {
  kind: string
  message?: string
  field?: Ref
  text?: Ref
  total?: Ref
  earlier?: Ref
  later?: Ref
  addends?: Ref[]
  minimum?: string | number | null
  maximum?: string | number | null
  tolerance?: string | number
  values?: string[]
}

export interface ShownField {
  key: string
  label: string
  value: Ref
}
