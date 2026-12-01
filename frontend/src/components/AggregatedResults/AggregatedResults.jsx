import { useCallback, useEffect, useState } from 'react'
import {
  downloadBatchResultCsv,
  getBatch,
  getBatchPlotImageUrl,
  getBatchPlots,
  getBatchResults,
} from '../../api/client/client.js'
import { PlotSelect } from '../PlotSelect/PlotSelect.jsx'

const POLL_MS = 2000
const FINISHED = ['done', 'done_with_errors']

// Aggregated plots and merged CSVs of a batch, shown under the batch table.
// The aggregate is built after the last job, so the component keeps polling the
// batch until aggregate.status is done or error, not just until the jobs finish.
export function AggregatedResults({ batchId }) {
  const [state, setState] = useState('waiting') // waiting | ready | error
  const [error, setError] = useState(null)
  const [plots, setPlots] = useState([])
  const [results, setResults] = useState([])

  useEffect(() => {
    let active = true
    let timer = null

    async function check() {
      try {
        const batch = await getBatch(batchId)
        if (!active) return
        const finished = FINISHED.includes(batch.status)
        if (finished && batch.aggregate.status === 'done') {
          const [plotItems, resultItems] = await Promise.all([
            getBatchPlots(batchId),
            getBatchResults(batchId),
          ])
          if (!active) return
          setPlots(plotItems)
          setResults(resultItems)
          setState('ready')
          return
        }
        if (finished && batch.aggregate.status === 'error') {
          setError(batch.aggregate.error)
          setState('error')
          return
        }
      } catch (err) {
        if (!active) return
        if (err.status === 404) {
          setError('Batch not found.')
          setState('error')
          return
        }
        // Network error or 409 just before the aggregate is saved: try again.
      }
      timer = setTimeout(check, POLL_MS)
    }

    check()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [batchId])

  // PlotSelect asks for an image only when it is chosen
  const loadImage = useCallback((name) => getBatchPlotImageUrl(batchId, name), [batchId])

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">Aggregated results</h2>
      {state === 'waiting' && (
        <p className="text-sm text-text-muted">
          Aggregated plots will be available when the batch is finished.
        </p>
      )}
      {state === 'error' && (
        <p role="alert" className="text-sm text-red-600">
          Aggregated plots could not be produced{error ? `: ${error}` : '.'}
        </p>
      )}
      {state === 'ready' && (
        <>
          {/* Same height while loading and when shown, so the page does not jump */}
          <div className="w-full max-w-xl [&_img]:h-[50vh] [&_img]:w-full [&_img]:object-contain [&_p]:h-[50vh] [&_p]:py-0 [&_p]:grid [&_p]:place-items-center">
            <PlotSelect key={batchId} plots={plots} loadImage={loadImage} />
          </div>
          {results.length > 0 && (
            <div className="flex flex-col gap-2">
              <h3 className="text-sm font-semibold">Merged data (CSV)</h3>
              <div className="flex flex-wrap gap-2">
                {results.map((result) => (
                  <button
                    key={result.name}
                    type="button"
                    onClick={() => downloadBatchResultCsv(batchId, result.name)}
                    className="px-3.5 py-1.5 rounded-lg text-xs font-semibold border border-border bg-bg text-text hover:bg-alga-light hover:text-alga hover:border-alga/40 transition-colors cursor-pointer"
                  >
                    ⬇ {result.name}.csv
                  </button>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </section>
  )
}