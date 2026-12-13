import { useEffect, useState } from 'react'
import { getStoragePaths, updateStoragePaths } from '../../api/client/client.js'

export function StorageSettingsModal({ isOpen, onClose }) {
  const [experimentsDir, setExperimentsDir] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [savedOk, setSavedOk] = useState(false)

  useEffect(() => {
    if (!isOpen) return
    let cancelled = false

    getStoragePaths()
      .then((data) => {
        if (!cancelled) setExperimentsDir(data.experiments_dir ?? '')
      })
      .catch(() => {
        if (!cancelled) setError('Could not load current folder settings.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [isOpen])

  if (!isOpen) return null

  async function handleSave(e) {
    e.preventDefault()
    setError(null)
    setSavedOk(false)
    setSaving(true)
    try {
      const res = await updateStoragePaths(experimentsDir.trim() || null)
      setExperimentsDir(res.experiments_dir ?? '')
      setSavedOk(true)
    } catch (err) {
      const detail = typeof err?.detail === 'string' ? err.detail : null
      setError(detail || err?.message || 'Directory does not exist.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="storage-settings-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-border bg-surface p-6 shadow-xl space-y-4 text-left">
        <div className="flex items-center justify-between">
          <h2 id="storage-settings-title" className="text-lg font-bold text-text">
            Settings
          </h2>
          <button
            type="button"
            aria-label="Close settings"
            onClick={onClose}
            className="text-sm text-text-muted hover:text-text cursor-pointer"
          >
            ✕
          </button>
        </div>

        <p className="text-xs text-text-muted">
          Set the base folder on the workstation where experiment directories (e.g.{' '}
          <code>49/</code>, <code>exp49/</code>) or video, trajectory and illumination files
          are stored.
        </p>

        <form onSubmit={handleSave} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="experiments-dir-input" className="text-sm font-semibold text-text">
              Experiments folder path
            </label>
            <input
              id="experiments-dir-input"
              type="text"
              disabled={loading || saving}
              placeholder="/home/agile-2026/experiments"
              value={experimentsDir}
              onChange={(e) => {
                setExperimentsDir(e.target.value)
                setSavedOk(false)
              }}
              className="w-full px-3 py-2 rounded-xl border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
            />
          </div>

          {error && (
            <p role="alert" className="text-xs font-medium text-red-600 dark:text-red-400">
              {error}
            </p>
          )}
          {savedOk && (
            <p className="text-xs font-medium text-emerald-700 dark:text-emerald-400">
              Path saved. Files will be resolved automatically by experiment ID.
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-sm font-semibold border border-border bg-bg text-text hover:bg-surface cursor-pointer"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={loading || saving}
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-alga text-white hover:bg-alga-hover disabled:opacity-50 cursor-pointer"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}