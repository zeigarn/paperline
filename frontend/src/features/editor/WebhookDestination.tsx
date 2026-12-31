import { useDestinations } from '../../api/queries'
import { t } from '../../i18n'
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
  const options: Record<string, string> = { '': t('Choose a destination') }
  for (const item of active)
    options[item.id] =
      `${item.name}, ${item.origin}${item.is_active ? '' : ` ${t('(not active)')}`}`
  if (value && !(value in options)) options[value] = t('A destination that does not exist')
  return (
    <SelectInput
      label={t('Destination')}
      hint={
        destinations.isSuccess && active.length === 0
          ? t('There is no destination yet. An administrator adds it in the settings.')
          : t('An administrator adds destinations in the settings.')
      }
      value={value}
      options={options}
      error={error}
      onChange={onChange}
    />
  )
}
