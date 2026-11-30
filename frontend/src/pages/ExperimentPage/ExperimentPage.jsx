import { useEffect, useRef, useState } from 'react'
import { SetupPanel } from '../../components/SetupPanel/SetupPanel.jsx'
import { useExperimentPageModel } from './ExperimentPage.model.js'
import styles from './ExperimentPage.module.css'

// Custom searchable dropdown for selecting an optical setup from a scrollable list
function SetupDropdown({ setups, selectedSetupId, onSelectSetup }) {
  // Local state for dropdown visibility and search filter text
  const [isOpen, setIsOpen] = useState(false)
  const [search, setSearch] = useState('')
  const dropdownRef = useRef(null)

  // Find the currently selected setup to display its name and default badge
  const selectedSetup = setups.find((s) => s.id === selectedSetupId)
  const label = selectedSetup
    ? `${selectedSetup.name} ${selectedSetup.is_default ? '(Default)' : ''}`
    : selectedSetupId === ''
    ? 'Custom / Modified'
    : 'Choose a setup'

  // Filter available setups based on the search query (case-insensitive)
  const filtered = setups.filter((s) =>
    s.name.toLowerCase().includes(search.toLowerCase()),
  )

  // Close dropdown when clicking outside of the dropdown container
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  return (
    <div ref={dropdownRef} className="relative flex-1 min-w-0">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="w-full flex items-center justify-between px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden cursor-pointer"
      >
        <span
          className={`truncate text-left ${selectedSetupId === '' ? 'italic text-text-muted' : 'font-medium'}`}
          title={label}
        >
          {label}
        </span>
        <span className="text-xs text-text-muted ml-2 shrink-0">▼</span>
      </button>

      {isOpen && (
        <div className="absolute left-0 right-0 top-full mt-1 z-30 bg-bg border border-border rounded-lg shadow-lg overflow-hidden">
          <div className="p-2 border-b border-border bg-surface/50">
            <input
              type="text"
              autoFocus
              placeholder="Search setup..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full px-2 py-1 text-xs rounded border border-border bg-bg text-text focus:border-alga focus:outline-hidden"
            />
          </div>
          <div className="max-h-48 overflow-y-auto divide-y divide-border/50">
            {filtered.length === 0 ? (
              <p className="p-3 text-xs text-text-muted text-center">No setup found</p>
            ) : (
              filtered.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => {
                    onSelectSetup(s.id)
                    setIsOpen(false)
                    setSearch('')
                  }}
                  className={`w-full text-left px-3 py-2 text-xs flex items-center justify-between hover:bg-surface transition-colors cursor-pointer ${
                    s.id === selectedSetupId ? 'bg-alga/10 text-alga font-semibold' : 'text-text'
                  }`}
                >
                  <span className="truncate mr-2" title={s.name}>{s.name}</span>
                  {s.is_default && (
                    <span className="px-1.5 py-0.5 text-2xs rounded bg-emerald-100 text-emerald-800 shrink-0">
                      Default
                    </span>
                  )}
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}

// Main page component for registering and editing experiment settings
export function ExperimentPage() {
  // Encapsulated state and business logic from ViewModel hook
  const model = useExperimentPageModel()
  // Reference to hidden file input for importing experiment settings
  const importInputRef = useRef(null)

  return (
    <div className={styles.container}>
      {/* Header and navigation */}
      <div className={styles.headerRow}>
        <div>
          <button
            type="button"
            onClick={model.goBack}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-text-muted hover:text-alga mb-2 transition-colors cursor-pointer"
          >
            ← Back to processing
          </button>
          <h1 className="text-2xl font-bold text-text">Experiment settings</h1>
          <p className="text-sm text-text-muted">
            Register a new experiment or edit the settings of an existing one.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={importInputRef}
            type="file"
            accept=".txt"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) model.handleImport(file)
              e.target.value = ''
            }}
          />
          <button
            type="button"
            disabled={model.transferring}
            onClick={() => importInputRef.current?.click()}
            className="px-3.5 py-2 rounded-lg text-sm font-semibold border border-border bg-bg text-text hover:bg-surface disabled:opacity-50 transition-colors cursor-pointer"
          >
            <i className="fa-solid fa-file-import text-alga"></i> Import
          </button>
          <button
            type="button"
            disabled={model.transferring}
            onClick={model.handleExport}
            className="px-3.5 py-2 rounded-lg text-sm font-semibold border border-border bg-bg text-text hover:bg-surface disabled:opacity-50 transition-colors cursor-pointer"
          >
            <i className="fa-solid fa-file-export text-alga"></i> Export
          </button>
          <button
            type="button"
            onClick={model.newExperiment}
            className="px-4 py-2 rounded-lg text-sm font-semibold bg-alga text-white hover:bg-alga-hover transition-colors cursor-pointer"
          >
            + New experiment
          </button>
        </div>
      </div>

      {/* Feedback banner */}
      {model.message && (
        <div
          role="alert"
          className={`mb-6 p-4 rounded-lg text-sm font-medium border ${
            model.message.type === 'success'
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-red-50 text-red-800 border-red-200'
          }`}
        >
          {model.message.text}
        </div>
      )}

      <div className={styles.grid}>
        {/* Left column: list of registered experiments */}
        <section className={styles.listCard}>
          <h2>Registered experiments ({model.experiments.length})</h2>
          {model.experiments.length === 0 ? (
            <p className="text-sm text-text-muted">No experiments registered.</p>
          ) : (
            <ul className={styles.expList}>
              {model.experiments.map((exp) => (
                <li
                  key={exp.exps}
                  onClick={() => model.selectExperiment(exp)}
                  className={`${styles.expItem} ${
                    model.selectedExpId === exp.exps ? styles.expItemActive : ''
                  }`}
                >
                  <div>
                    <span className="font-semibold text-text">Exp {exp.exps}</span>
                    <span className="text-xs text-text-muted block">
                      Illum: {exp.ill} · {exp.intensity} µW
                    </span>
                  </div>
                  <span className="text-xs font-medium text-alga">
                    {model.selectedExpId === exp.exps ? 'Editing' : 'Edit →'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Right column: experiment settings form */}
        <section className={styles.formCard}>
          <h2 className="text-lg font-bold text-text mb-4">
            {model.isEditing ? `Edit experiment ${model.formData.exps}` : 'Experiment settings'}
          </h2>

          <form onSubmit={model.save} noValidate className="space-y-4">
            {/* Setup Selector dropdown and Save as setup */}
            <div className={styles.fieldGroup}>
              <div className="flex items-center justify-between">
                <label htmlFor="setup" className="font-bold text-text">
                  Setup
                </label>
                <button
                  type="button"
                  onClick={model.openManageSetupsModal}
                  className="text-xs font-semibold text-alga hover:underline cursor-pointer"
                >
                  Saved setups ({model.setups.length}) →
                </button>
              </div>
              <div className="flex items-center gap-2">
                <SetupDropdown
                  setups={model.setups}
                  selectedSetupId={model.selectedSetupId}
                  onSelectSetup={model.onSelectSetup}
                />
                <button
                  type="button"
                  onClick={model.openSaveSetupModal}
                  className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-border bg-bg text-text hover:bg-surface transition-colors cursor-pointer shrink-0"
                >
                  Save as setup
                </button>
              </div>
              <span className="text-xs text-text-muted">
                Values are copied into the experiment: editing a setup later does not change experiments already saved.
              </span>
            </div>

            {/* Single / Multiple registration mode (Luca US-29.4) & 1. exps */}
            <div className="col-span-full p-4 rounded-xl border border-border bg-bg/50 space-y-4">
              {!model.isEditing && (
                <fieldset className="space-y-1.5">
                  <legend className="text-sm font-semibold text-text">
                    Registration mode
                  </legend>
                  <div className="inline-flex p-1 bg-bg border border-border rounded-xl w-full">
                    <label
                      className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                        !model.isBatchMode
                          ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                          : 'text-text-muted hover:text-text'
                      }`}
                    >
                      <input
                        type="radio"
                        name="registrationMode"
                        checked={!model.isBatchMode}
                        onChange={() => model.setBatchMode(false)}
                        className="sr-only"
                      />
                      Single
                    </label>

                    <label
                      className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                        model.isBatchMode
                          ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                          : 'text-text-muted hover:text-text'
                      }`}
                    >
                      <input
                        type="radio"
                        name="registrationMode"
                        checked={model.isBatchMode}
                        onChange={() => model.setBatchMode(true)}
                        className="sr-only"
                      />
                      Multiple
                    </label>
                  </div>
                </fieldset>
              )}

              <div className={styles.fieldGroup}>
                <label htmlFor="exps">
                  {model.isBatchMode ? 'Experiment IDs' : 'exps'}
                </label>

                {model.isBatchMode ? (
                  <>
                    <input
                      id="exps"
                      type="text"
                      placeholder="E.g. 466-472, 475, 480-490"
                      value={model.batchIdsInput}
                      onChange={(e) => model.updateBatchIds(e.target.value)}
                      className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
                    />
                    <span
                      className={
                        model.batchPreview.overLimit
                          ? styles.fieldError
                          : styles.fieldDesc
                      }
                    >
                      {model.batchPreview.summary ||
                        'Comma-separated IDs and inclusive ranges (e.g. 466-472, 475)'}
                    </span>
                  </>
                ) : (
                  <>
                    <input
                      id="exps"
                      type="number"
                      min="0"
                      step="1"
                      disabled={model.isEditing}
                      value={model.formData.exps}
                      onChange={(e) => model.updateField('exps', e.target.value)}
                      className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden disabled:opacity-60"
                    />
                    <span className={styles.fieldDesc}>Experiment number</span>
                  </>
                )}

                {model.errors.exps && (
                  <span className={styles.fieldError}>{model.errors.exps}</span>
                )}
              </div>
            </div>

            {/* 2. exp_type */}
            <div className={styles.fieldGroup}>
              <label htmlFor="exp_type">exp_type</label>
              <select
                id="exp_type"
                value={model.formData.exp_type}
                onChange={(e) => model.updateField('exp_type', Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              >
                {model.EXP_TYPES.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className={styles.fieldDesc}>
                0 none, 1 normal, 2 gaussian, 3 outside ring, 4 single cell, 5 LED
              </span>
              {model.errors.exp_type && (
                <span className={styles.fieldError}>{model.errors.exp_type}</span>
              )}
            </div>

            {/* 3. ill */}
            <div className={styles.fieldGroup}>
              <label htmlFor="ill">ill</label>
              <input
                id="ill"
                type="number"
                min="0"
                step="1"
                value={model.formData.ill}
                onChange={(e) => model.updateField('ill', e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              />
              <span className={styles.fieldDesc}>
                Illumination image number, illumination&lt;N&gt;.tiff
              </span>
              {model.errors.ill && (
                <span className={styles.fieldError}>{model.errors.ill}</span>
              )}
            </div>

            {/* 4. int (JSON field is intensity) */}
            <div className={styles.fieldGroup}>
              <label htmlFor="intensity">int</label>
              <input
                id="intensity"
                type="number"
                min="0"
                step="any"
                value={model.formData.intensity}
                onChange={(e) => model.updateField('intensity', e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              />
              <span className={styles.fieldDesc}>Illumination intensity, µW</span>
              {model.errors.intensity && (
                <span className={styles.fieldError}>{model.errors.intensity}</span>
              )}
            </div>

            {/* 5. pix_arr */}
            <div className={styles.fieldGroup}>
              <label htmlFor="pix_arr">pix_arr</label>
              <input
                id="pix_arr"
                type="number"
                min="0.000001"
                step="any"
                value={model.formData.pix_arr}
                onChange={(e) => model.updateField('pix_arr', e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              />
              <span className={styles.fieldDesc}>Pixel size, µm/pixel</span>
              {model.errors.pix_arr && (
                <span className={styles.fieldError}>{model.errors.pix_arr}</span>
              )}
            </div>

            {/* 6. no_skip */}
            <div className={styles.fieldGroup}>
              <label htmlFor="no_skip">no_skip</label>
              <div className="flex items-center gap-2 mt-1">
                <input
                  id="no_skip"
                  type="checkbox"
                  checked={model.formData.no_skip}
                  onChange={(e) => model.updateField('no_skip', e.target.checked)}
                  className="rounded border-border text-alga focus:ring-alga cursor-pointer"
                />
                <span className="text-sm text-text">Include in analysis</span>
              </div>
              <span className={styles.fieldDesc}>Include in analysis</span>
            </div>

            {/* 7. ctr */}
            <div className={styles.fieldGroup}>
              <label htmlFor="ctr">ctr</label>
              <select
                id="ctr"
                value={model.formData.ctr}
                onChange={(e) => model.updateField('ctr', Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              >
                {model.CTR_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className={styles.fieldDesc}>
                Illumination centre: 0 centre, 1 right, −1 left
              </span>
              {model.errors.ctr && (
                <span className={styles.fieldError}>{model.errors.ctr}</span>
              )}
            </div>

            {/* 8. fluo */}
            <div className={styles.fieldGroup}>
              <label htmlFor="fluo">fluo</label>
              <select
                id="fluo"
                value={model.formData.fluo}
                onChange={(e) => model.updateField('fluo', Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              >
                {model.FLUO_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className={styles.fieldDesc}>
                Fluorescence image: 0 none, 1 ring, 2 gaussian
              </span>
              {model.errors.fluo && (
                <span className={styles.fieldError}>{model.errors.fluo}</span>
              )}
            </div>

            {/* 9. lin */}
            <div className={styles.fieldGroup}>
              <label htmlFor="lin">lin</label>
              <select
                id="lin"
                value={model.formData.lin}
                onChange={(e) => model.updateField('lin', Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              >
                {model.LIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className={styles.fieldDesc}>Linear illumination</span>
              {model.errors.lin && (
                <span className={styles.fieldError}>{model.errors.lin}</span>
              )}
            </div>

            {/* 10. axis */}
            <div className={styles.fieldGroup}>
              <label htmlFor="axis">axis</label>
              <select
                id="axis"
                value={model.formData.axis}
                onChange={(e) => model.updateField('axis', Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
              >
                {model.AXIS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <span className={styles.fieldDesc}>
                Axis of the linear gradient: 0 x, 1 y
              </span>
              {model.errors.axis && (
                <span className={styles.fieldError}>{model.errors.axis}</span>
              )}
            </div>

            {/* Form buttons */}
            <div className="flex items-center justify-end gap-3 pt-4 border-t border-border">
              {model.isEditing && (
                <button
                  type="button"
                  onClick={model.newExperiment}
                  className="px-4 py-2 rounded-lg text-sm font-semibold border border-border bg-bg text-text hover:bg-surface transition-colors cursor-pointer"
                >
                  Cancel
                </button>
              )}
              <button
                type="submit"
                disabled={model.loading}
                className="px-5 py-2 rounded-lg text-sm font-semibold bg-alga text-white hover:bg-alga-hover disabled:opacity-50 transition-colors cursor-pointer"
              >
                {model.loading ? 'Saving…' : 'Save settings'}
              </button>
            </div>
          </form>
        </section>
      </div>

      {/* Saved setups modal: save or manage */}
      {Boolean(model.setupModalMode) && (
        <SetupPanel
          key={model.setupModalMode}
          mode={model.setupModalMode}
          isOpen={Boolean(model.setupModalMode)}
          onClose={model.closeSetupModal}
          setups={model.setups}
          currentValues={model.formData}
          onSaveCurrentAsSetup={model.saveCurrentAsSetup}
          onEditSetup={model.editSetup}
          onDeleteSetup={model.deleteSavedSetup}
          onSetDefault={model.setDefaultSetup}
          onApplySetup={model.applySetup}
          error={model.setupActionError}
          success={model.setupActionSuccess}
          clearMessages={() => {
            model.setSetupActionError(null)
            model.setSetupActionSuccess(null)
          }}
        />
      )}
    </div>
  )
}