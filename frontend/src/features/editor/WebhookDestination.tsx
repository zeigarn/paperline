import { useDestinations } from '../../api/queries'
import { ErrorNote } from '../../ui/kit'
import { SelectInput } from './inputs'

export function WebhookDestination({
  value,
  error,
  onChange,
}: {
  value: string
  error?: string
  onChange: (id: string) => void
}) {
  const destinations = useDestinations()
  if (destinations.isError) return <ErrorNote error={destinations.error} />
  const active = (destinations.data ?? []).filter((item) => item.is_active || item.id === value)
  const options: Record<string, string> = { '': 'Choose a destination' }
  for (const item of active)
    options[item.id] = `${item.name}, ${item.origin}${item.is_active ? '' : ' (not active)'}`
  if (value && !(value in options)) options[value] = 'A destination that does not exist'
  return (
    <SelectInput
      label="Destination"
      hint={
        destinations.isSuccess && active.length === 0
          ? 'There is no destination yet. An administrator adds it in the settings.'
          : 'An administrator adds destinations in the settings.'
      }
      value={value}
      options={options}
      error={error}
      onChange={onChange}
    />
  )
}
