/** The settings of one step: one form for each of the ten node types. */
import { useState } from 'react'
import type { ReactNode } from 'react'
import type {
  Case,
  Condition,
  ExtractField,
  InputField,
  Label,
  Ref,
  Rule,
  ScalarValue,
  ShownField,
} from '../../workflow/config'
import {
  casesOf,
  isRef,
  outputsOf,
  removePort,
  renameOutput,
  slug,
  updateStep,
} from '../../workflow/edit'
import type { Draft } from '../../workflow/edit'
import type { GraphNode } from '../../workflow/nodeTypes'
import {
  CheckInput,
  ListInput,
  NameInput,
  RefInput,
  SelectInput,
  TextInput,
  ValueInput,
} from './inputs'
import { each, lower, numberHint, t } from '../../i18n'
import { Field } from '../../ui/kit'
import { WebhookDestination } from './WebhookDestination'

export interface FormProps {
  graph: Draft
  node: GraphNode
  /** `name` joins changes that belong together, so that one "undo" takes back a whole word. */
  change: (graph: Draft, name?: string) => void
  /** The problem that the server found at this place of the settings. */
  errorAt: (...path: (string | number)[]) => string | undefined
}

const FIELD_TYPES = { text: 'Text', decimal: 'Number', date: 'Date', boolean: 'Yes or no' } as const
const EXTRACT_TYPES = { ...FIELD_TYPES, choice: 'One of several options', list: 'List' } as const

export function Settings(props: FormProps) {
  const { node } = props
  switch (node.type) {
    case 'trigger.manual':
      return <ManualForm {...props} />
    case 'trigger.document':
      return <p>{t('The run starts when somebody uploads a PDF or a text file.')}</p>
    case 'document.read':
      return (
        <p>
          {t(
            'Reads the text of the uploaded file. A scanned page has no text, so the step refuses it instead of guessing.',
          )}
        </p>
      )
    case 'ai.extract':
      return <ExtractForm {...props} />
    case 'ai.classify':
      return <ClassifyForm {...props} />
    case 'validate':
      return <RulesForm {...props} />
    case 'branch':
      return <BranchForm {...props} />
    case 'approval':
      return <ApprovalForm {...props} />
    case 'record.save':
      return <RecordForm {...props} />
    case 'webhook.send':
      return <WebhookForm {...props} />
    default:
      return (
        <p>
          {t('This version of the editor does not know the step “{type}”.', { type: node.type })}
        </p>
      )
  }
}

function useConfig<Shape>({ graph, node, change }: FormProps) {
  // A draft can be incomplete, so every setting can be missing.
  const config = (node.config ?? {}) as Partial<Shape>
  const set = (values: Partial<Shape>, name?: string) =>
    change(
      updateStep(graph, node.id, { config: { ...config, ...values } }),
      name && `${node.id}.${name}`,
    )
  return [config, set] as const
}

function ManualForm(props: FormProps) {
  const { graph, node, change, errorAt } = props
  const [{ fields = [] }, set] = useConfig<{ fields: InputField[] }>(props)
  return (
    <ListInput
      title={t('Form')}
      one="field"
      summary={(field) => field.label}
      most={20}
      items={fields}
      create={() => ({
        key: slug(
          'field',
          fields.map((field) => field.key),
        ),
        label: t('New field'),
        type: 'text' as const,
      })}
      onChange={(next) => set({ fields: next })}
    >
      {(field, update, index) => (
        <>
          <TextInput
            label={t('Label')}
            maxLength={60}
            value={field.label}
            error={errorAt('fields', index, 'label')}
            onChange={(label) => {
              // The name follows the label. References to the old name follow too.
              const others = fields.filter((_, other) => other !== index).map((item) => item.key)
              const key = slug(label, others)
              const config = {
                ...node.config,
                fields: fields.with(index, { ...field, label, key }),
              }
              change(
                renameOutput(updateStep(graph, node.id, { config }), node.id, field.key, key),
                `${node.id}.label.${index}`,
              )
            }}
          />
          <SelectInput
            label={t('Type')}
            value={field.type ?? 'text'}
            options={each(FIELD_TYPES)}
            onChange={(type) => update({ ...field, type, multiline: false })}
          />
          <CheckInput
            label={t('Must be filled in')}
            checked={field.required !== false}
            onChange={(required) => update({ ...field, required })}
          />
          {(field.type ?? 'text') === 'text' && (
            <CheckInput
              label={t('Several lines')}
              checked={field.multiline === true}
              onChange={(multiline) => update({ ...field, multiline })}
            />
          )}
          {field.type !== 'boolean' && (
            <TextInput
              label={t('Example')}
              optional
              hint={t('The start form can fill it in.')}
              value={field.example ?? ''}
              lines={field.multiline ? 3 : undefined}
              onChange={(example) =>
                set({ fields: fields.with(index, { ...field, example }) }, `example.${index}`)
              }
            />
          )}
        </>
      )}
    </ListInput>
  )
}

function SourceAndInstructions(props: FormProps & { hint: string }) {
  const { graph, node, errorAt, hint } = props
  const [config, set] = useConfig<{ source: Ref; instructions: string }>(props)
  return (
    <>
      <RefInput
        label={t('Text to read')}
        graph={graph}
        step={node.id}
        value={config.source}
        error={errorAt('source')}
        onChange={(source) => set({ source })}
      />
      <TextInput
        label={t('Instructions for the model')}
        optional
        hint={hint}
        lines={3}
        maxLength={1000}
        value={config.instructions ?? ''}
        onChange={(instructions) => set({ instructions }, 'instructions')}
      />
    </>
  )
}

function ExtractForm(props: FormProps) {
  const { graph, node, change, errorAt } = props
  const [{ fields = [] }, set] = useConfig<{ fields: ExtractField[] }>(props)
  const rename = (index: number, key: string) => {
    const field = fields[index]
    if (!field) return
    const config = { ...node.config, fields: fields.with(index, { ...field, key }) }
    change(renameOutput(updateStep(graph, node.id, { config }), node.id, field.key, key))
  }
  return (
    <>
      <SourceAndInstructions
        {...props}
        hint={t('Only what the fields below cannot say, for example who the supplier is.')}
      />
      <ListInput
        title={t('Fields to extract')}
        one="field"
        summary={(field) => field.key}
        items={fields}
        error={errorAt('fields')}
        create={(): ExtractField => ({
          key: slug(
            'field',
            fields.map((field) => field.key),
          ),
          description: '',
          type: 'text',
        })}
        onChange={(next) => set({ fields: next })}
      >
        {(field, update, index) => (
          <>
            <NameInput
              label={t('Name')}
              value={field.key}
              taken={fields.filter((item) => item !== field).map((item) => item.key)}
              error={errorAt('fields', index, 'key')}
              onChange={(key) => rename(index, key)}
            />
            <TextInput
              label={t('What to look for')}
              optional
              maxLength={300}
              value={field.description ?? ''}
              onChange={(description) =>
                set({ fields: fields.with(index, { ...field, description }) }, `about.${index}`)
              }
            />
            <SelectInput
              label={t('Type')}
              value={field.type ?? 'text'}
              options={each(EXTRACT_TYPES)}
              onChange={(type) =>
                update({
                  key: field.key,
                  description: field.description,
                  type,
                  ...(type === 'choice' ? { choices: field.choices ?? [] } : {}),
                  ...(type === 'list'
                    ? { columns: [{ key: 'name', description: '', type: 'text' as const }] }
                    : {}),
                })
              }
            />
            {field.type === 'choice' && (
              <LinesInput
                label={t('Options')}
                values={field.choices ?? []}
                error={errorAt('fields', index)}
                onChange={(choices) =>
                  set({ fields: fields.with(index, { ...field, choices }) }, `choices.${index}`)
                }
              />
            )}
            {field.type === 'list' && (
              <ListInput
                title={t('Columns')}
                one="column"
                summary={(column) => column.key}
                most={10}
                items={field.columns ?? []}
                error={errorAt('fields', index)}
                create={() => ({
                  key: slug(
                    'column',
                    (field.columns ?? []).map((column) => column.key),
                  ),
                  description: '',
                  type: 'text' as const,
                })}
                onChange={(columns) => update({ ...field, columns })}
              >
                {(column, changeColumn) => (
                  <>
                    <NameInput
                      label={t('Name')}
                      value={column.key}
                      taken={(field.columns ?? [])
                        .filter((item) => item !== column)
                        .map((item) => item.key)}
                      onChange={(key) => changeColumn({ ...column, key })}
                    />
                    <SelectInput
                      label={t('Type')}
                      value={column.type ?? 'text'}
                      options={each(FIELD_TYPES)}
                      onChange={(type) => changeColumn({ ...column, type })}
                    />
                  </>
                )}
              </ListInput>
            )}
          </>
        )}
      </ListInput>
    </>
  )
}

/** One value per line. The text stays as it is while somebody types, empty lines do not count. */
function LinesInput({
  label,
  values,
  error,
  onChange,
}: {
  label: string
  values: string[]
  error?: string
  onChange: (values: string[]) => void
}) {
  const [text, setText] = useState<string | null>(null)
  return (
    <Field label={label} hint={t('One per line.')} error={error}>
      {(props) => (
        <textarea
          {...props}
          className="input"
          rows={4}
          value={text ?? values.join('\n')}
          onChange={(event) => {
            setText(event.target.value)
            const lines = event.target.value.split('\n').map((line) => line.trim())
            onChange([...new Set(lines.filter(Boolean))])
          }}
          onBlur={() => setText(null)}
        />
      )}
    </Field>
  )
}

function ClassifyForm(props: FormProps) {
  const { errorAt } = props
  const [{ labels = [] }, set] = useConfig<{ labels: Label[] }>(props)
  return (
    <>
      <SourceAndInstructions {...props} hint={t('For example how to decide in unclear cases.')} />
      <ListInput
        title={t('Labels')}
        one="label"
        summary={(label) => label.name}
        most={20}
        items={labels}
        error={errorAt('labels')}
        create={(): Label => ({
          name: slug(
            'label',
            labels.map((label) => label.name),
          ),
          description: '',
        })}
        onChange={(next) => set({ labels: next })}
      >
        {(label, update, index) => (
          <>
            <NameInput
              label={t('Name')}
              value={label.name}
              taken={labels.filter((item) => item !== label).map((item) => item.name)}
              onChange={(name) => update({ ...label, name })}
            />
            <TextInput
              label={t('When it fits')}
              optional
              maxLength={300}
              value={label.description ?? ''}
              onChange={(description) =>
                set({ labels: labels.with(index, { ...label, description }) }, `about.${index}`)
              }
            />
          </>
        )}
      </ListInput>
    </>
  )
}

/** The label of a value, or nothing if none is chosen yet. */
function nameOf(graph: Draft, ref: Ref | undefined): string {
  const [, id, , ...path] = ref?.$ref.split('.') ?? []
  const node = graph.nodes.find((item) => item.id === id)
  const output = node && outputsOf(node).find((item) => item.path === path.join('.'))
  return output?.label ?? ''
}

const RULES = {
  required: 'Has a value',
  decimal_range: 'Number is in a range',
  sum_equals: 'Sum is correct',
  valid_date: 'Is a date',
  date_order: 'Dates are in order',
  one_of: 'Is one of these values',
  appears_in_text: 'Appears in the document',
} as const
type RuleKind = keyof typeof RULES
const NO_VALUE: Ref = { $ref: '' }

/** A new rule keeps the value that the old one checked. */
function emptyRule(kind: RuleKind, field: Ref = NO_VALUE): Rule {
  switch (kind) {
    case 'decimal_range':
      return { kind, field, minimum: '0', maximum: null }
    case 'sum_equals':
      return { kind, addends: [field], total: NO_VALUE, tolerance: '0.01' }
    case 'date_order':
      return { kind, earlier: field, later: NO_VALUE }
    case 'one_of':
      return { kind, field, values: [] }
    case 'appears_in_text':
      return { kind, field, text: NO_VALUE }
    default:
      return { kind, field }
  }
}

function describeRule(graph: Draft, rule: Rule): string {
  const name = nameOf(graph, rule.field ?? rule.total ?? rule.later)
  const kind = t(RULES[rule.kind as RuleKind])
  return name ? `${name}: ${lower(kind.charAt(0))}${kind.slice(1)}` : kind
}

function RulesForm(props: FormProps) {
  const { graph, node, errorAt } = props
  const [{ rules = [] }, set] = useConfig<{ rules: Rule[] }>(props)
  const where = { graph, step: node.id }
  return (
    <ListInput
      title={t('Checks')}
      one="check"
      summary={(rule) => describeRule(graph, rule)}
      items={rules}
      error={errorAt('rules')}
      create={() => emptyRule('required')}
      onChange={(next) => set({ rules: next })}
    >
      {(rule, update, index) => {
        const ref = (key: 'field' | 'text' | 'total' | 'earlier' | 'later', label: string) => (
          <RefInput
            {...where}
            label={label}
            value={rule[key]}
            error={errorAt('rules', index, key)}
            onChange={(value) => update({ ...rule, [key]: value })}
          />
        )
        const number = (key: 'minimum' | 'maximum' | 'tolerance', label: string, hint?: string) => (
          <TextInput
            label={label}
            hint={hint ?? numberHint()}
            optional={key !== 'tolerance'}
            value={String(rule[key] ?? '')}
            error={errorAt('rules', index, key)}
            onChange={(text) =>
              set(
                { rules: rules.with(index, { ...rule, [key]: text.trim() || null }) },
                `${key}.${index}`,
              )
            }
          />
        )
        return (
          <>
            <SelectInput
              label={t('Kind')}
              value={rule.kind as RuleKind}
              options={each(RULES)}
              onChange={(kind) =>
                update(emptyRule(kind, rule.field ?? rule.earlier ?? rule.addends?.[0]))
              }
            />
            {rule.field && ref('field', t('Value'))}
            {rule.kind === 'decimal_range' && (
              <>
                {number('minimum', t('Smallest allowed number'))}
                {number('maximum', t('Largest allowed number'))}
                {errorAt('rules', index) && (
                  <p className="font-medium text-bad">{errorAt('rules', index)}</p>
                )}
              </>
            )}
            {rule.kind === 'sum_equals' && (
              <>
                <ListInput
                  title={t('Add these numbers')}
                  one="number"
                  summary={(addend) => nameOf(graph, addend)}
                  most={10}
                  items={rule.addends ?? []}
                  error={errorAt('rules', index, 'addends')}
                  create={() => NO_VALUE}
                  onChange={(addends) => update({ ...rule, addends })}
                >
                  {(addend, changeAddend, position) => (
                    <RefInput
                      {...where}
                      label={t('Number {number}', { number: position + 1 })}
                      value={addend}
                      onChange={changeAddend}
                    />
                  )}
                </ListInput>
                {ref('total', t('The sum has to be'))}
                {number('tolerance', t('Allowed difference'), t('For rounding, for example 0.01'))}
              </>
            )}
            {rule.kind === 'date_order' && (
              <>
                {ref('earlier', t('Earlier date'))}
                {ref('later', t('Later date'))}
              </>
            )}
            {rule.kind === 'one_of' && (
              <LinesInput
                label={t('Allowed values')}
                values={rule.values ?? []}
                error={errorAt('rules', index, 'values')}
                onChange={(values) =>
                  set({ rules: rules.with(index, { ...rule, values }) }, `values.${index}`)
                }
              />
            )}
            {rule.kind === 'appears_in_text' && ref('text', t('Text of the document'))}
            <TextInput
              label={t('Message if it fails')}
              optional
              hint={t('Without it, the check writes its own message.')}
              maxLength={200}
              value={rule.message ?? ''}
              onChange={(message) =>
                set({ rules: rules.with(index, { ...rule, message }) }, `message.${index}`)
              }
            />
          </>
        )
      }}
    </ListInput>
  )
}

const OPERATORS = {
  equals: 'is',
  not_equals: 'is not',
  greater_than: 'is greater than',
  less_than: 'is less than',
  contains: 'contains',
  is_empty: 'is empty',
  is_not_empty: 'is not empty',
} as const
type Operator = keyof typeof OPERATORS

function describeCondition(graph: Draft, { field, operator, value }: Condition): string {
  const name = nameOf(graph, field)
  if (!name) return ''
  const comparison = t(OPERATORS[operator as Operator])
  if (operator.endsWith('empty')) return `${name} ${comparison}`
  return t('{name} {comparison} {value}', { name, comparison, value: String(value ?? '') })
}

/** "true" and "false" in a condition mean yes and no, because a text never equals them. */
const readScalar = (text: string): ScalarValue =>
  text === 'true' ? true : text === 'false' ? false : text

function BranchForm(props: FormProps) {
  const { graph, node, change, errorAt } = props
  const cases = casesOf(node)
  const [, set] = useConfig<{ cases: Case[] }>(props)
  return (
    <>
      <p className="text-ink-soft">
        {t('The first case that fits decides. If none fits, the run continues with “Otherwise”.')}
      </p>
      <ListInput
        title={t('Cases')}
        one="case"
        summary={(item) => item.label}
        most={10}
        items={cases}
        error={errorAt('cases')}
        create={(): Case => ({
          name: slug('case', ['case', ...cases.map((item) => item.name)]),
          label: t('New case'),
          match: 'all',
          conditions: [{ field: NO_VALUE, operator: 'equals', value: '' }],
        })}
        onChange={(next, removed) => {
          const updated = updateStep(graph, node.id, { config: { ...node.config, cases: next } })
          change(removed ? removePort(updated, node.id, removed.name) : updated)
        }}
      >
        {(item, update, index) => (
          <>
            <TextInput
              label={t('Name')}
              maxLength={60}
              value={item.label}
              error={errorAt('cases', index, 'label')}
              onChange={(label) =>
                set({ cases: cases.with(index, { ...item, label }) }, `label.${index}`)
              }
            />
            {item.conditions.length > 1 && (
              <SelectInput
                label={t('Fits if')}
                value={item.match ?? 'all'}
                options={{ all: t('all conditions are true'), any: t('one condition is true') }}
                onChange={(match) => update({ ...item, match })}
              />
            )}
            <ListInput
              title={t('Conditions')}
              one="condition"
              summary={(item) => describeCondition(graph, item)}
              most={10}
              items={item.conditions}
              create={(): Condition => ({ field: NO_VALUE, operator: 'equals', value: '' })}
              onChange={(conditions) => update({ ...item, conditions })}
            >
              {(condition, updateCondition, position) => (
                <>
                  <RefInput
                    graph={graph}
                    step={node.id}
                    label={t('Value')}
                    value={condition.field}
                    error={errorAt('cases', index, 'conditions', position, 'field')}
                    onChange={(field) => updateCondition({ ...condition, field })}
                  />
                  <SelectInput
                    label={t('Comparison')}
                    value={condition.operator as Operator}
                    options={each(OPERATORS)}
                    onChange={(operator) =>
                      updateCondition({
                        ...condition,
                        operator,
                        value: operator.endsWith('empty') ? null : (condition.value ?? ''),
                      })
                    }
                  />
                  {!condition.operator.endsWith('empty') && (
                    <CompareInput
                      graph={graph}
                      field={condition.field}
                      hint={
                        /^(greater|less)_than$/.test(condition.operator) ? numberHint() : undefined
                      }
                      value={condition.value ?? ''}
                      onChange={(value) =>
                        set(
                          {
                            cases: cases.with(index, {
                              ...item,
                              conditions: item.conditions.with(position, { ...condition, value }),
                            }),
                          },
                          `value.${index}.${position}`,
                        )
                      }
                    />
                  )}
                </>
              )}
            </ListInput>
          </>
        )}
      </ListInput>
    </>
  )
}

/** Offers the possible values if they are known: labels, options, or yes and no. */
function CompareInput({
  graph,
  field,
  hint,
  value,
  onChange,
}: {
  graph: Draft
  field: Ref
  hint?: string
  value: ScalarValue
  onChange: (value: ScalarValue) => void
}) {
  const known = possibleValues(graph, field)
  if (!known)
    return (
      <TextInput
        label={t('Compare with')}
        hint={hint}
        value={String(value ?? '')}
        onChange={(text) => onChange(text)}
      />
    )
  const current = String(value ?? '')
  const options = { ...(current in known ? {} : { [current]: current || t('Choose') }), ...known }
  return (
    <SelectInput
      label={t('Compare with')}
      value={current}
      options={options}
      onChange={(text) => onChange(readScalar(text))}
    />
  )
}

export function possibleValues(graph: Draft, field: Ref): Record<string, string> | undefined {
  const [, id, , ...path] = field.$ref.split('.')
  const node = graph.nodes.find((item) => item.id === id)
  if (!node) return undefined
  const key = path.join('.')
  const same = (values: string[]) => Object.fromEntries(values.map((value) => [value, value]))
  if (node.type === 'ai.classify' && key === 'label')
    return same(((node.config?.labels ?? []) as unknown as Label[]).map((label) => label.name))
  if (node.type === 'ai.extract') {
    const found = ((node.config?.fields ?? []) as unknown as ExtractField[]).find(
      (item) => item.key === key,
    )
    if (found?.type === 'choice') return same((found.choices ?? []).filter(Boolean))
  }
  const output = outputsOf(node).find((item) => item.path === key)
  return output?.type === 'boolean' ? { true: t('Yes'), false: t('No') } : undefined
}

function ApprovalForm(props: FormProps) {
  const { graph, node, errorAt } = props
  const [config, set] = useConfig<{
    instructions: string
    fields: ShownField[]
    allow_self_approval: boolean
    unique_by: string[]
  }>(props)
  const fields = config.fields ?? []
  const unique = config.unique_by ?? []
  const taken = (field?: ShownField) =>
    fields.filter((item) => item !== field).map((item) => item.key)
  return (
    <>
      <TextInput
        label={t('Instructions for the approver')}
        optional
        lines={3}
        maxLength={500}
        value={config.instructions ?? ''}
        onChange={(instructions) => set({ instructions }, 'instructions')}
      />
      <ListInput
        title={t('Values to show')}
        one="value"
        summary={(field) => field.label}
        items={fields}
        error={errorAt('fields')}
        create={(): ShownField => ({
          key: slug('value', taken()),
          label: t('New value'),
          value: NO_VALUE,
        })}
        onChange={(next, removed) =>
          set({
            fields: next,
            // A value that is not shown any more cannot identify the case.
            ...(removed && { unique_by: unique.filter((key) => key !== removed.key) }),
          })
        }
      >
        {(field, update, index) => (
          <>
            <RefInput
              graph={graph}
              step={node.id}
              label={t('Value')}
              value={field.value}
              error={errorAt('fields', index, 'value')}
              onChange={(value) => {
                const isNew = field.value.$ref === ''
                const label = isNew
                  ? (nameOf(graph, value) || t('Value')).slice(0, 60)
                  : field.label
                const key = isNew
                  ? slug(value.$ref.split('.').at(-1) ?? '', taken(field))
                  : field.key
                update({ key, label, value })
              }}
            />
            <TextInput
              label={t('Label')}
              maxLength={60}
              value={field.label}
              error={errorAt('fields', index, 'label')}
              onChange={(label) =>
                set({ fields: fields.with(index, { ...field, label }) }, `label.${index}`)
              }
            />
          </>
        )}
      </ListInput>
      {fields.length > 0 && (
        <fieldset>
          <legend className="font-medium">{t('Warn if these values were approved before')}</legend>
          <p className="mt-0.5 mb-2 text-small text-ink-soft">
            {t(
              'Choose what identifies a case, for example the supplier and the invoice number. If an earlier request with the same values was approved, the approver has to confirm it. The same file is always found.',
            )}
          </p>
          <div className="space-y-1.5">
            {fields.map((field) => (
              <CheckInput
                key={field.key}
                label={field.label}
                checked={unique.includes(field.key)}
                onChange={(chosen) =>
                  set({
                    unique_by: fields
                      .map((item) => item.key)
                      .filter((key) => (key === field.key ? chosen : unique.includes(key))),
                  })
                }
              />
            ))}
          </div>
          {errorAt('unique_by') && (
            <p className="mt-1.5 text-small font-medium text-bad">{errorAt('unique_by')}</p>
          )}
        </fieldset>
      )}
      <CheckInput
        label={t('The person who starts a run may also approve it')}
        checked={config.allow_self_approval ?? false}
        onChange={(allow) => set({ allow_self_approval: allow })}
      />
    </>
  )
}

/** Names and values of a record or a webhook. */
function DataInput(props: FormProps & { title: string; note?: ReactNode; fixed?: boolean }) {
  const { graph, node, errorAt, title, note } = props
  const [{ data = {} }, set] = useConfig<{ data: Record<string, Ref | ScalarValue> }>(props)
  const entries = Object.entries(data)
  const save = (next: [string, Ref | ScalarValue][], name?: string) =>
    set({ data: Object.fromEntries(next) }, name)
  return (
    <>
      {note}
      <ListInput
        title={title}
        one="value"
        summary={([key]) => key}
        items={entries}
        error={errorAt('data')}
        create={(): [string, Ref | ScalarValue] => [slug('value', Object.keys(data)), NO_VALUE]}
        onChange={(next) => save(next)}
      >
        {([key, value], update, index) => (
          <>
            <NameInput
              label={t('Name')}
              value={key}
              taken={Object.keys(data).filter((item) => item !== key)}
              onChange={(name) => update([name, value])}
            />
            <ValueInput
              graph={graph}
              step={node.id}
              label={t('Value')}
              value={value}
              error={errorAt('data', key)}
              onChange={(next) =>
                isRef(next)
                  ? update([key, next])
                  : save(entries.with(index, [key, next]), `data.${index}`)
              }
            />
          </>
        )}
      </ListInput>
    </>
  )
}

function RecordForm(props: FormProps) {
  const [config, set] = useConfig<{ collection: string }>(props)
  return (
    <>
      <NameInput
        label={t('Collection')}
        hint={t('All records with this name appear in one table.')}
        value={config.collection ?? ''}
        taken={[]}
        error={props.errorAt('collection')}
        onChange={(collection) => set({ collection })}
      />
      <DataInput {...props} title={t('Values to save')} />
    </>
  )
}

function WebhookForm(props: FormProps) {
  const [config, set] = useConfig<{ destination_id: string }>(props)
  return (
    <>
      <WebhookDestination
        value={config.destination_id ?? ''}
        error={props.errorAt('destination_id')}
        onChange={(destination_id) => set({ destination_id })}
      />
      <DataInput
        {...props}
        title={t('Values to send')}
        note={
          <p className="text-ink-soft">
            {t(
              'Values of a model or a document can only be sent after an approval. Choose the ones with “(approved)”.',
            )}
          </p>
        }
      />
    </>
  )
}
