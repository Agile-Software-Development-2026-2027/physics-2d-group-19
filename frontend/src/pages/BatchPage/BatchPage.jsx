import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getBatch } from '../../api/client/client.js'
import { AggregatedResults } from '../../components/AggregatedResults/AggregatedResults.jsx'
import { PHASES } from '../ProcessingPage/ProcessingPage.model.ts'

const STATUS_LABELS = { ...PHASES, done: 'Done', error: 'Failed' }

const BATCH_LABELS = {
  queued: 'Queued',
  running: 'Running',
  done: 'Finished',
  done_with_errors: 'Finished with errors',
}

// The jobs are over, and so are the aggregated plots (32.1), which run after them
function isFinished(batch) {
  const jobsOver =
    batch.status === 'done' || batch.status === 'done_with_errors'
  return jobsOver && batch.aggregate?.status !== 'pending'
}

export function BatchPage({ pollMs = 2000 }) {
  const { batchId } = useParams()
  const [batch, setBatch] = useState(null)
  const [message, setMessage] = useState(null)

  // Polling of GET /api/jobs/batch/{batch_id}, until the batch is finished
  useEffect(() => {
    sessionStorage.setItem('lastBatchId', batchId)
    let active = true
    let timer = null

    const load = async () => {
      try {
        const data = await getBatch(batchId)
        if (!active) return
        setBatch(data)
        setMessage(null)
        if (isFinished(data)) return
      } catch (err) {
        if (!active) return
        if (err.status === 404) {
          setMessage('Batch not found.')
          return
        }
        setMessage('Could not load the batch, trying again…')
      }
      timer = setTimeout(load, pollMs)
    }

    load()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [batchId, pollMs])

  const finished = batch ? batch.done + batch.failed : 0
  const percent = batch?.total ? Math.round((finished / batch.total) * 100) : 0

  return (
    <main className="max-w-[1200px] mx-auto p-6 space-y-6">
      <h1 className="text-2xl font-semibold">Batch processing</h1>

      {message && (
        <p
          role="alert"
          className="px-4 py-2 rounded-lg border border-border bg-surface"
        >
          {message}
        </p>
      )}

      {batch && (
        <>
          <section className="space-y-2">
            <p className="text-sm">
              <strong>{BATCH_LABELS[batch.status] ?? batch.status}</strong>
              {' · '}
              {batch.done} of {batch.total} done, {batch.failed} failed
            </p>
            <div
              role="progressbar"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="h-2 w-full rounded-full bg-bg border border-border overflow-hidden"
            >
              <div
                className="h-full bg-alga transition-all"
                style={{ width: `${percent}%` }}
              />
            </div>
          </section>

          <div className="overflow-x-auto border border-border rounded-xl">
            <table className="w-full text-sm text-left">
              <thead className="bg-bg text-text-muted">
                <tr>
                  <th className="px-3 py-2 font-semibold">Experiment</th>
                  <th className="px-3 py-2 font-semibold">Status</th>
                  <th className="px-3 py-2 font-semibold">Error</th>
                  <th className="px-3 py-2 font-semibold">Results</th>
                </tr>
              </thead>
              <tbody>
                {batch.jobs.map((job) => (
                  <tr key={job.job_id} className="border-t border-border">
                    <td className="px-3 py-2 font-semibold">{job.exp_id}</td>
                    <td className="px-3 py-2">
                      {STATUS_LABELS[job.status] ?? job.status}
                    </td>
                    <td className="px-3 py-2">{job.error ?? '—'}</td>
                    <td className="px-3 py-2">
                      {job.status === 'done' ? (
                        <Link
                          to={`/risultati/${job.job_id}`}
                          className="text-alga font-semibold"
                        >
                          Open results
                        </Link>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <AggregatedResults batchId={batchId} />
        </>
      )}
    </main>
  )
}
