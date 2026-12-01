import { useEffect, useRef, useState } from 'react'
import { PLOT_TITLES } from './plotTitles.js'

// One plot at a time, chosen from a drop-down menu (US-33).
// plots: [{ name, url, error }] as returned by GET .../plots
// loadImage(name): Promise of an object URL for that plot
// titles: readable names, by plot name
// An image is loaded only the first time it is chosen, then kept in memory.
// Give the component a key (the job or batch id) so it starts over when it changes.
export function PlotSelect({ plots, loadImage, titles = PLOT_TITLES }) {
  const [selected, setSelected] = useState(null)
  // name -> object URL, or null if loading failed
  const [images, setImages] = useState({})
  const requested = useRef(new Set())
  const created = useRef([])

  const current = plots.find((plot) => plot.name === selected) ?? plots[0]
  const name = current?.url ? current.name : null

  useEffect(() => {
    if (!name || requested.current.has(name)) return
    requested.current.add(name)
    loadImage(name)
      .then((src) => {
        created.current.push(src)
        setImages((prev) => ({ ...prev, [name]: src }))
      })
      .catch(() => setImages((prev) => ({ ...prev, [name]: null })))
  }, [name, loadImage])

  // Free the images when the component goes away
  useEffect(() => {
    const urls = created.current
    return () => urls.forEach((src) => URL.revokeObjectURL(src))
  }, [])

  if (plots.length === 0) return null

  const title = (plotName) => titles[plotName] ?? plotName
  const src = name ? images[name] : null

  let status = null
  if (!current.url) status = 'Plot not available'
  else if (src === null) status = 'Could not load the plot.'
  else if (src === undefined) status = 'Loading…'

  const position = plots.indexOf(current)
  // The previous or next plot, going round at the ends
  const step = (delta) =>
    setSelected(plots[(position + delta + plots.length) % plots.length].name)

  const onKeyDown = (e) => {
    if (e.target.tagName === 'SELECT') return
    if (e.key === 'ArrowLeft') step(-1)
    if (e.key === 'ArrowRight') step(1)
  }

  const arrowClass =
    'w-9 h-9 grid place-items-center rounded-lg border border-border bg-bg text-text-muted hover:text-alga hover:border-alga/40 hover:bg-alga-light transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-default'

  return (
    <section
      aria-label="Plots"
      onKeyDown={onKeyDown}
      className="flex flex-col gap-3 p-4 rounded-xl border border-border bg-surface"
    >
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="plot-select" className="text-sm font-semibold mr-1">
          Plot
        </label>
        <button
          type="button"
          aria-label="Previous plot"
          disabled={plots.length < 2}
          onClick={() => step(-1)}
          className={arrowClass}
        >
          <i className="fa-solid fa-chevron-left" aria-hidden="true" />
        </button>
        <select
          id="plot-select"
          value={current.name}
          onChange={(e) => setSelected(e.target.value)}
          className="min-w-64 px-3 py-2 rounded-lg border border-border bg-bg text-sm text-text focus:outline-none focus:ring-2 focus:ring-alga/50"
        >
          {plots.map((plot) => (
            <option key={plot.name} value={plot.name}>
              {title(plot.name)}
            </option>
          ))}
        </select>
        <button
          type="button"
          aria-label="Next plot"
          disabled={plots.length < 2}
          onClick={() => step(1)}
          className={arrowClass}
        >
          <i className="fa-solid fa-chevron-right" aria-hidden="true" />
        </button>
        <span className="text-xs text-text-muted tabular-nums">
          {position + 1} / {plots.length}
        </span>
        {src && (
          <a
            href={src}
            download={`${current.name}.png`}
            className="ml-auto px-3.5 py-1.5 rounded-lg text-xs font-semibold border border-alga text-alga no-underline hover:bg-alga hover:text-white transition-colors"
          >
            <i className="fa-solid fa-download mr-1.5" aria-hidden="true" />
            Download
          </a>
        )}
      </div>
      {/* A light graph-paper sheet behind the plot */}
      <div className="rounded-lg border border-border p-3 bg-[linear-gradient(var(--color-border)_1px,transparent_1px),linear-gradient(90deg,var(--color-border)_1px,transparent_1px)] bg-[size:24px_24px]">
        {status ? (
          <p className="py-24 text-center text-sm text-text-muted">{status}</p>
        ) : (
          <img
            src={src}
            alt={title(current.name)}
            className="w-full h-auto rounded-md bg-white shadow-sm"
          />
        )}
      </div>
    </section>
  )
}
