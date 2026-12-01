import { useCallback, useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  getPlotImageUrl,
  getPlotsList,
  getElaborationResults,
  downloadElaborationResultCsv,
  getJobConfig,
} from '../../api/client/client.js'
import { GifViewer } from '../../components/GifViewer/GifViewer.jsx'
import { PlotSelect } from '../../components/PlotSelect/PlotSelect.jsx'
import styles from './ResultsPage.module.css'

const PARAM_GROUPS = [
  ['tracking', 'Tracking'],
  ['analysis', 'Analysis'],
  ['filters', 'Filters'],
]

const EXP_TYPE_NAMES = [
  'none',
  'normal',
  'gaussian',
  'outside ring',
  'single cell',
  'LED',
]

// Readable names of the CSV files (RESULT_NAMES in backend/app/services/results.py)
const CSV_TITLES = {
  theta: 'Orientation θ',
  theta_y: 'Orientation θ, y',
  theta_y_axis0: 'Orientation θ, y (axis x)',
  theta_y_axis1: 'Orientation θ, y (axis y)',
  flux: 'Flux',
  angle: 'Angle',
  omega: 'Angular velocity ω',
  tumbling_orientation: 'Tumbling orientation',
  tumbling_duration: 'Tumbling duration',
  nt_stats: 'Cells over time N(t)',
}

// true/false/null are not readable as they are
function formatValue(value) {
  if (value === true) return 'yes'
  if (value === false) return 'no'
  if (value === null || value === undefined) return '—'
  return String(value)
}

// The physical values of the experiment, shown under the title
function experimentFacts(exp) {
  return [
    ['Type', EXP_TYPE_NAMES[exp.exp_type] ?? exp.exp_type],
    ['Illumination', `illumination${exp.ill}.tiff`],
    ['Intensity', `${exp.intensity} µW`],
    ['Pixel size', `${exp.pix_arr} µm/px`],
  ]
}

export function ResultsPage() {
  const { jobId } = useParams()
  const navigate = useNavigate()
  const [plots, setPlots] = useState([])
  const [message, setMessage] = useState(null)
  const [results, setResults] = useState([])
  const [config, setConfig] = useState(null)
  const [configError, setConfigError] = useState(false)

  // The job is already finished when we get here: no polling, one load.
  useEffect(() => {
    let active = true

    getPlotsList(jobId)
      .then((items) => {
        if (!active) return
        setPlots(items)
      })
      .catch((err) => {
        if (!active) return
        setMessage(
          err.status === 409
            ? 'The processing has not finished yet.'
            : 'Could not load the plots.',
        )
      })

    getElaborationResults(jobId)
      .then((items) => {
        if (!active) return
        setResults(items)
      })
      .catch((err) => {
        if (!active) return
        setMessage(
          err.status === 409
            ? 'The processing has not finished yet.'
            : 'Could not load the CSV files.',
        )
      })

    // Jobs created before 23.1 have no config (404): only the header and the
    // parameters box say so, plots and CSVs still work.
    getJobConfig(jobId)
      .then((data) => {
        if (!active) return
        setConfig(data)
      })
      .catch(() => {
        if (!active) return
        setConfigError(true)
      })

    return () => {
      active = false
    }
  }, [jobId])

  // PlotSelect asks for an image only when it is chosen
  const loadImage = useCallback((name) => getPlotImageUrl(jobId, name), [jobId])

  const exp = config?.experiment

  return (
    <main className={styles.resultsPage}>
      <header className={`${styles.hero} ${styles.reveal}`}>
        <div className={styles.heroText}>
          <p className={styles.eyebrow}>
            Processing results · job <code>{jobId}</code>
          </p>
          <h1>{exp ? `Experiment ${exp.exps}` : 'Processing results'}</h1>
          {config && (
            <p className={styles.heroDate}>
              Processed on{' '}
              {new Date(config.created_at).toLocaleString('en-GB', {
                dateStyle: 'long',
                timeStyle: 'short',
              })}
              {config.inputs?.video && ` · from ${config.inputs.video}`}
            </p>
          )}
          {exp && (
            <dl className={styles.facts}>
              {experimentFacts(exp).map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        <button
          type="button"
          onClick={() => navigate('/processing')}
          className="shrink-0 px-4 py-2 rounded-lg text-sm font-semibold bg-alga text-white hover:bg-alga-hover transition-colors cursor-pointer"
        >
          <i className="fa-solid fa-plus mr-2" aria-hidden="true" />
          New processing
        </button>
      </header>

      {message && (
        <p role="alert" className={styles.resultsMessage}>
          <i className="fa-solid fa-circle-exclamation" aria-hidden="true" />
          {message}
        </p>
      )}

      <div className={styles.layout}>
        <div className={styles.reveal} style={{ animationDelay: '80ms' }}>
          <PlotSelect key={jobId} plots={plots} loadImage={loadImage} />
        </div>

        <aside className={styles.sidebar}>
          {results.length > 0 && (
            <section
              className={`${styles.panel} ${styles.reveal}`}
              style={{ animationDelay: '160ms' }}
            >
              <h2>Data</h2>
              <p className={styles.panelHint}>
                One CSV file per quantity, with every value
              </p>
              <ul className={styles.csvList}>
                {results.map((result) => (
                  <li key={result.name}>
                    <button
                      type="button"
                      onClick={() =>
                        downloadElaborationResultCsv(jobId, result.name)
                      }
                      title={`Download ${result.name}.csv`}
                      className={styles.csvButton}
                    >
                      <span className={styles.csvTitle}>
                        {CSV_TITLES[result.name] ?? result.name}
                      </span>
                      <i className="fa-solid fa-download" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section
            className={`${styles.panel} ${styles.reveal}`}
            style={{ animationDelay: '240ms' }}
          >
            <h2>Parameters</h2>
            {config ? (
              PARAM_GROUPS.map(([group, label]) => (
                <details key={group} className={styles.paramGroup}>
                  <summary>{label}</summary>
                  <dl>
                    {Object.entries(config.params[group]).map(
                      ([name, value]) => (
                        <div key={name} className={styles.configRow}>
                          <dt>{name}</dt>
                          <dd>{formatValue(value)}</dd>
                        </div>
                      ),
                    )}
                  </dl>
                </details>
              ))
            ) : (
              <p className={styles.panelHint}>
                {configError ? 'Parameters not available.' : 'Loading…'}
              </p>
            )}
          </section>
        </aside>
      </div>

      <GifViewer jobId={jobId} />
    </main>
  )
}
