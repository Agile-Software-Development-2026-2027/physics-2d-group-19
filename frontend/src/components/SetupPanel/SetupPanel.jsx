import { useState } from 'react'

// Modal component supporting 'save' (quick create) and 'manage' (list/edit/delete)
export function SetupPanel({
  mode,
  isOpen,
  onClose,
  setups,
  currentValues,
  onSaveCurrentAsSetup,
  onEditSetup,
  onDeleteSetup,
  onSetDefault,
  onApplySetup,
  error,
  success,
  clearMessages,
}) {
  const [newSetupName, setNewSetupName] = useState('')
  const [makeDefault, setMakeDefault] = useState(false)
  const [editingId, setEditingId] = useState(null)
  const [editName, setEditName] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (!isOpen) return null

  // Handle creating a new setup from current form values
  const handleCreate = async (e) => {
    e.preventDefault()
    if (!newSetupName.trim()) return
    setIsSubmitting(true)
    const ok = await onSaveCurrentAsSetup(newSetupName, makeDefault)
    setIsSubmitting(false)
    if (ok) {
      setTimeout(() => onClose(), 800)
    }
  }

  // Start inline renaming for a setup
  const startRename = (setup) => {
    setEditingId(setup.id)
    setEditName(setup.name)
    clearMessages?.()
  }

  // Submit setup renaming via PUT
  const handleSaveRename = async (id) => {
    if (!editName.trim()) return
    setIsSubmitting(true)
    const ok = await onEditSetup(id, { name: editName.trim() })
    setIsSubmitting(false)
    if (ok) {
      setEditingId(null)
      setEditName('')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
        <div className="bg-bg border border-border rounded-xl shadow-xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden">
            {/* Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
            <h2 className="text-lg font-bold text-text">
                {mode === 'save' ? 'Save as setup' : 'Saved setups'}
            </h2>
            <button
                type="button"
                onClick={onClose}
                className="text-text-muted hover:text-text p-1 rounded-lg transition-colors cursor-pointer"
                aria-label="Close"
            >
                ✕
            </button>
            </div>

            {/* Feedback messages */}
            {(error || success) && (
            <div className="px-6 pt-4">
                {error && (
                <div role="alert" className="p-3 rounded-lg text-sm bg-red-50 text-red-800 border border-red-200">
                    {typeof error === 'string' ? error : JSON.stringify(error)}
                </div>
                )}
                {success && (
                <div role="alert" className="p-3 rounded-lg text-sm bg-emerald-50 text-emerald-800 border border-emerald-200">
                    {success}
                </div>
                )}
            </div>
            )}

            {/* Body */}
            <div className="p-6 overflow-y-auto">
            {mode === 'save' ? (
                /* Compact modal to save current values */
                <form onSubmit={handleCreate} className="space-y-4">
                <p className="text-sm text-text-muted">
                    Save the optical parameters currently set in the form as a reusable setup.
                </p>

                {currentValues && (
                    <div className="p-3 rounded-lg bg-surface/70 border border-border text-xs text-text-muted space-y-1">
                    <span className="font-semibold text-text">Values being saved:</span>
                    <p>
                        ill: <strong>{currentValues.ill}</strong> · int: <strong>{currentValues.intensity} µW</strong> · pix_arr: <strong>{currentValues.pix_arr}</strong> · exp_type: <strong>{currentValues.exp_type}</strong>
                    </p>
                    <p>
                        ctr: <strong>{currentValues.ctr}</strong> · fluo: <strong>{currentValues.fluo}</strong> · lin: <strong>{currentValues.lin ? 1 : 0}</strong> · axis: <strong>{currentValues.axis}</strong>
                    </p>
                    </div>
                )}

                <div className="space-y-1.5">
                    <label htmlFor="setup-name-input" className="text-xs font-semibold text-text">
                    Setup name
                    </label>
                    <input
                    id="setup-name-input"
                    type="text"
                    autoFocus
                    placeholder="e.g. Fluo 250W"
                    value={newSetupName}
                    onChange={(e) => {
                        setNewSetupName(e.target.value)
                        clearMessages?.()
                    }}
                    maxLength={60}
                    className="w-full px-3 py-2 rounded-lg border border-border bg-bg text-text text-sm focus:border-alga focus:outline-hidden"
                    />
                </div>

                <label className="flex items-center gap-2 text-xs text-text-muted cursor-pointer">
                    <input
                    type="checkbox"
                    checked={makeDefault}
                    onChange={(e) => setMakeDefault(e.target.checked)}
                    className="rounded border-border text-alga focus:ring-alga"
                    />
                    Set as default setup
                </label>

                <div className="flex justify-end gap-2 pt-2">
                    <button
                    type="button"
                    onClick={onClose}
                    className="px-4 py-2 text-sm font-semibold rounded-lg border border-border bg-bg text-text hover:bg-surface cursor-pointer"
                    >
                    Cancel
                    </button>
                    <button
                    type="submit"
                    disabled={isSubmitting || !newSetupName.trim()}
                    className="px-5 py-2 text-sm font-semibold rounded-lg bg-alga text-white hover:bg-alga-hover disabled:opacity-50 transition-colors cursor-pointer"
                    >
                    Save setup
                    </button>
                </div>
                </form>
            ) : (
                /* Management panel: list, rename, default, delete */
                <div className="space-y-3">
                <p className="text-xs text-text-muted mb-2">
                    Manage your saved presets. Renaming or deleting a setup will not alter previously saved experiments.
                </p>
                {setups.map((setup) => {
                    const isEditingThis = editingId === setup.id
                    return (
                        <div
                        key={setup.id}
                        className="p-3 rounded-lg border border-border bg-bg flex flex-col sm:flex-row sm:items-center justify-between gap-3 min-w-0"
                        >
                        <div className="space-y-1 flex-1 min-w-0">
                            {isEditingThis ? (
                            <form
                                onSubmit={(e) => {
                                e.preventDefault()
                                handleSaveRename(setup.id)
                                }}
                                className="flex items-center gap-2 w-full min-w-0"
                            >
                                <input
                                type="text"
                                value={editName}
                                onChange={(e) => setEditName(e.target.value)}
                                maxLength={60}
                                autoFocus
                                className="flex-1 min-w-0 px-2.5 py-1 text-sm border border-border rounded bg-bg text-text focus:border-alga focus:outline-hidden"
                                placeholder="Setup name..."
                                />
                                <button
                                type="submit"
                                disabled={isSubmitting || !editName.trim()}
                                className="text-xs font-semibold px-3 py-1 bg-alga text-white rounded hover:bg-alga-hover disabled:opacity-50 shrink-0 cursor-pointer"
                                >
                                Save
                                </button>
                                <button
                                type="button"
                                onClick={() => setEditingId(null)}
                                className="text-xs px-2.5 py-1 border border-border rounded text-text-muted hover:bg-surface shrink-0 cursor-pointer"
                                >
                                Cancel
                                </button>
                            </form>
                            ) : (
                            <div className="flex items-center gap-2 min-w-0">
                                <span
                                className="font-semibold text-text text-sm truncate"
                                title={setup.name}
                                >
                                {setup.name}
                                </span>
                                {setup.is_default && (
                                <span className="px-2 py-0.5 text-xs font-semibold rounded bg-emerald-100 text-emerald-800 shrink-0">
                                    Default
                                </span>
                                )}
                            </div>
                            )}
                            <p className="text-xs text-text-muted truncate">
                            ill: {setup.ill} · int: {setup.intensity} µW · pix_arr: {setup.pix_arr} · type: {setup.exp_type}
                            </p>
                        </div>

                        {!isEditingThis && (
                            <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                            <button
                                type="button"
                                onClick={() => {
                                onApplySetup(setup)
                                onClose()
                                }}
                                className="px-2.5 py-1 text-xs font-semibold rounded border border-border bg-bg text-text hover:bg-surface transition-colors cursor-pointer"
                                title="Load these values into the form"
                            >
                                Use
                            </button>
                            {!setup.is_default && (
                                <button
                                type="button"
                                onClick={() => onSetDefault(setup)}
                                className="px-2 py-1 text-xs rounded border border-border bg-bg text-text-muted hover:text-text hover:bg-surface transition-colors cursor-pointer"
                                title="Set as default setup"
                                >
                                Set default
                                </button>
                            )}
                            <button
                                type="button"
                                onClick={() => startRename(setup)}
                                className="p-1 text-xs text-text-muted hover:text-text transition-colors cursor-pointer"
                                title="Rename setup"
                            >
                                ✎
                            </button>
                            <button
                                type="button"
                                disabled={setups.length === 1}
                                onClick={() => onDeleteSetup(setup.id)}
                                className="p-1 text-xs text-red-600 hover:text-red-700 disabled:opacity-30 transition-colors cursor-pointer"
                                title={setups.length === 1 ? 'Cannot delete the only setup' : 'Delete setup'}
                            >
                                🗑
                            </button>
                            </div>
                        )}
                        </div>
                    )
                })}
                </div>
            )}
            </div>

            {/* Footer for manage mode */}
            {mode === 'manage' && (
            <div className="px-6 py-3 border-t border-border flex justify-end">
                <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-lg text-sm font-semibold border border-border bg-bg text-text hover:bg-surface transition-colors cursor-pointer"
                >
                Close
                </button>
            </div>
            )}
        </div>
    </div>
  )
}