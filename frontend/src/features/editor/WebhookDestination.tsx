import { TextInput } from './inputs'

export function WebhookDestination({
  value,
  error,
  onChange,
}: {
  value: string
  error?: string
  onChange: (id: string) => void
}) {
  return <TextInput label="Destination" value={value} error={error} onChange={onChange} />
}
