import type { ReactNode } from 'react'
import type { Schemas } from '../../api/client'
import { useSystemStatus } from '../../api/queries'
import { formatBytes, formatDuration } from '../../format'
import { StatusIcon } from '../../ui/Status'
import { ErrorNote, Loading, Notice, Time } from '../../ui/kit'
import { Section } from './Section'

type Status = Schemas['SystemStatus']

export function System() {
  const status = useSystemStatus()
  if (status.isPending) return <Loading what="the system status" />
  if (status.isError) return <ErrorNote error={status.error} retry={() => void status.refetch()} />
  return <SystemView status={status.data} />
}

function SystemView({ status }: { status: Status }) {
  const { queue, workers } = status
  const alive = workers.filter((worker) => worker.is_alive)
  return (
    <div className="max-w-5xl">
      {alive.length === 0 && (
        <div className="mb-8">
          <Notice tone="bad">
            <strong>No worker is running.</strong> Runs can be started, but nothing happens until a
            worker takes them. Start one with “paperline worker”.
          </Notice>
        </div>
      )}
      <Section title="Workers" note="They execute the steps. Each reports every ten seconds.">
        {workers.length === 0 ? (
          <p className="text-ink-soft">No worker has reported in the last 24 hours.</p>
        ) : (
          <ul className="space-y-5">
            {workers.map((worker) => (
              <Worker key={worker.id} worker={worker} />
            ))}
          </ul>
        )}
      </Section>
      <Section title="Queue" note="Steps that a worker has to execute.">
        <Facts>
          <Fact name="Due now">
            {queue.due}
            {queue.oldest_due_seconds !== null &&
              `, the oldest for ${formatDuration(queue.oldest_due_seconds * 1000)}`}
          </Fact>
          <Fact name="In progress">{queue.running}</Fact>
          <Fact name="Wait for their next attempt">{queue.delayed}</Fact>
        </Facts>
      </Section>
      <Section title="Documents">
        <Facts>
          <Fact name="Files">{status.storage.documents}</Fact>
          <Fact name="Size">{formatBytes(status.storage.bytes)}</Fact>
        </Facts>
      </Section>
      <Section title="Webhooks" note="Webhooks only reach public addresses.">
        {status.private_webhook_hosts.length === 0 ? (
          <p>There are no exceptions.</p>
        ) : (
          <>
            <p>The configuration of the server also allows these private addresses:</p>
            <ul className="mt-1.5 font-medium">
              {status.private_webhook_hosts.map((host) => (
                <li key={host}>{host}</li>
              ))}
            </ul>
          </>
        )}
      </Section>
      <Section title="Versions">
        <Facts>
          <Fact name="Paperline">{status.version}</Fact>
          <Fact name="PostgreSQL">{status.database_version}</Fact>
          <Fact name="Database schema">{status.schema_revision}</Fact>
        </Facts>
      </Section>
    </div>
  )
}

function Worker({ worker }: { worker: Schemas['WorkerOut'] }) {
  return (
    <li className="flex gap-3">
      <span className="mt-0.5">
        <StatusIcon status={worker.is_alive ? 'succeeded' : 'failed'} size={20} />
      </span>
      <div className="min-w-0">
        <p className="font-semibold wrap-anywhere">{worker.id}</p>
        <p>
          {!worker.is_alive ? (
            <>
              Lost since <Time value={worker.last_seen_at} />. Its steps were given to other
              workers.
            </>
          ) : worker.is_busy ? (
            'Executes a step'
          ) : (
            'Ready for work'
          )}
        </p>
        {worker.is_alive && (
          <p className="flex items-start gap-1.5 text-ink-soft">
            <span className={worker.ai_available ? '' : 'font-medium text-bad'}>
              {worker.ai_provider === 'mock'
                ? 'Stored answers instead of a model'
                : worker.ai_model}
              : {worker.ai_detail}
            </span>
          </p>
        )}
        <p className="text-small text-ink-soft">
          Version {worker.version}, started <Time value={worker.started_at} />
        </p>
      </div>
    </li>
  )
}

const Facts = ({ children }: { children: ReactNode }) => (
  <dl className="grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-3">{children}</dl>
)

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-ink-soft">{name}</dt>
      <dd className="text-[1.0625rem] font-semibold">{children}</dd>
    </div>
  )
}
