import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  getExperiments,
  saveExperiment,
  exportExperiments,
  importExperiments,
  getSetups,
  createSetup,
  updateSetup,
  deleteSetup,
  createExperimentsBatch,
} from '../../api/client/client.js'
import { parseAndValidateExperimentIds } from '../../utility/splitExperimentID.js'

// Default values populated when initiating a new experiment
export const DEFAULT_EXPERIMENT = {
  exps: '',
  exp_type: 1,
  ill: 14,
  intensity: 180,
  pix_arr: 1.041667,
  no_skip: true,
  ctr: 0,
  fluo: 0,
  lin: 0,
  axis: 0,
}

// Select dropdown options matching backend ExperimentSettings field descriptions
export const EXP_TYPES = [
  { value: 0, label: '0 = none' },
  { value: 1, label: '1 = normal' },
  { value: 2, label: '2 = gaussian' },
  { value: 3, label: '3 = outside' },
  { value: 4, label: '4 = single cell' },
  { value: 5, label: '5 = LED' },
]

export const CTR_OPTIONS = [
  { value: -1, label: '-1 = left' },
  { value: 0, label: '0 = centre' },
  { value: 1, label: '1 = right' },
]

export const FLUO_OPTIONS = [
  { value: 0, label: '0 = none' },
  { value: 1, label: '1 = ring' },
  { value: 2, label: '2 = gaussian' },
]

export const LIN_OPTIONS = [
  { value: 0, label: '0 = no' },
  { value: 1, label: '1 = yes' },
]

export const AXIS_OPTIONS = [
  { value: 0, label: '0 = x' },
  { value: 1, label: '1 = y' },
]

// Validate a single field against ExperimentSettings schema constraints
export function validateExperimentField(field, value) {
  if (field === 'exps') {
    if (
      value === '' ||
      value === null ||
      Number.isNaN(Number(value)) ||
      Number(value) < 0 ||
      !Number.isInteger(Number(value))
    ) {
      return 'Enter a valid experiment number (integer >= 0)'
    }
  }
  if (field === 'ill') {
    if (
      value === '' ||
      value === null ||
      Number.isNaN(Number(value)) ||
      Number(value) < 0 ||
      !Number.isInteger(Number(value))
    ) {
      return 'The illumination number must be an integer >= 0'
    }
  }
  if (field === 'intensity') {
    if (
      value === '' ||
      value === null ||
      Number.isNaN(Number(value)) ||
      Number(value) < 0
    ) {
      return 'The intensity must be >= 0'
    }
  }
  if (field === 'pix_arr') {
    if (
      value === '' ||
      value === null ||
      Number.isNaN(Number(value)) ||
      Number(value) <= 0
    ) {
      return 'The pixel size must be greater than 0'
    }
  }
  return null
}

// Format API error responses, mapping Pydantic 422 detail arrays to readable strings
function formatApiError(err, fallback = 'Operation failed.') {
  if (typeof err?.detail === 'string') return err.detail
  if (Array.isArray(err?.detail)) {
    return err.detail
      .map((d) => {
        const field = d.loc?.[d.loc.length - 1]
        return field ? `${field}: ${d.msg}` : d.msg || JSON.stringify(d)
      })
      .join('; ')
  }
  return err?.message || fallback
}

// Custom hook encapsulating state, validation, and API interactions for ExperimentPage
export function useExperimentPageModel() {
  const navigate = useNavigate()

  const [experiments, setExperiments] = useState([])
  const [selectedExpId, setSelectedExpId] = useState(null)
  const [formData, setFormData] = useState(DEFAULT_EXPERIMENT)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState({})
  const [message, setMessage] = useState(null)
  const [isEditing, setIsEditing] = useState(false)
  const [transferring, setTransferring] = useState(false)

  // Batch mode state (US-29.4)
  const [isBatchMode, setIsBatchMode] = useState(false)
  const [batchIdsInput, setBatchIdsInput] = useState('')
  const [batchPreview, setBatchPreview] = useState({
    ids: [],
    invalidTokens: [],
    overLimit: false,
    summary: '',
  })

  // State for experimental setups and setup modal (US-29.2)
  const [setups, setSetups] = useState([])
  const [selectedSetupId, setSelectedSetupId] = useState('')
  const [setupModalMode, setSetupModalMode] = useState(null)
  const [setupActionError, setSetupActionError] = useState(null)
  const [setupActionSuccess, setSetupActionSuccess] = useState(null)

  const setBatchMode = (enabled) => {
    setIsBatchMode(enabled)
    setErrors((prev) => {
      const next = { ...prev }
      delete next.exps
      return next
    })
    setMessage(null)
  }

  const updateBatchIds = (value) => {
    setBatchIdsInput(value)
    setBatchPreview(parseAndValidateExperimentIds(value))
    if (errors.exps) {
      setErrors((prev) => {
        const next = { ...prev }
        delete next.exps
        return next
      })
    }
  }

  // Open modal in 'save' mode to store current form values as a new setup
  const openSaveSetupModal = () => {
    setSetupActionError(null)
    setSetupActionSuccess(null)

    // Check whether the 8 optical values in the form are valid
    const opticalErrors = ['ill', 'intensity', 'pix_arr']
      .map((f) => {
        const err = validateExperimentField(f, formData[f])
        return err ? `${f}: ${err}` : null
      })
      .filter(Boolean)

    if (opticalErrors.length > 0) {
      setSetupActionError(`Form contains invalid values: ${opticalErrors.join('; ')}`)
    }

    setSetupModalMode('save')
  }

  // Open modal in 'manage' mode to view, rename, default or delete setups
  const openManageSetupsModal = () => {
    setSetupActionError(null)
    setSetupActionSuccess(null)
    setSetupModalMode('manage')
  }

  // Close the setup modal
  const closeSetupModal = () => {
    setSetupModalMode(null)
  }

  // Copy the 8 optical/physical values from a setup into formData (exps and no_skip are preserved)
  const applySetup = (setup) => {
    if (!setup) return
    if (setup.id) {
      setSelectedSetupId(setup.id)
    }
    setFormData((prev) => ({
      ...prev,
      ill: setup.ill,
      intensity: setup.intensity,
      pix_arr: setup.pix_arr,
      exp_type: setup.exp_type,
      ctr: setup.ctr,
      fluo: setup.fluo,
      lin: setup.lin,
      axis: setup.axis,
    }))
    // Clear validation errors on the optical fields
    setErrors((prev) => {
      const next = { ...prev }
      delete next.ill
      delete next.intensity
      delete next.pix_arr
      return next
    })
  }

  // Fetch list of saved setups and optionally auto-select/prefill the default one
  const fetchSetups = (keepCurrentSelection = false) => {
    return getSetups()
      .then((data) => {
        const list = data || []
        setSetups(list)
        const defaultSetup = list.find((s) => s.is_default) || list[0]

        if (!keepCurrentSelection && defaultSetup) {
          setSelectedSetupId(defaultSetup.id)
          applySetup(defaultSetup)
        } else if (keepCurrentSelection && selectedSetupId) {
          const exists = list.some((s) => s.id === selectedSetupId)
          if (!exists && defaultSetup) {
            setSelectedSetupId(defaultSetup.id)
          }
        }
        return list
      })
      .catch(() => [])
  }

  // Fetch list of registered experiments on component mount
  const fetchExperiments = () => {
    getExperiments()
      .then((data) => setExperiments(data || []))
      .catch(() =>
        setMessage({ type: 'error', text: 'Could not load the experiments.' }),
      )
  }

  // Initial load of experiments and setups on mount
  useEffect(() => {
    fetchExperiments()
    fetchSetups(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Handle user selecting a setup from the dropdown
  const onSelectSetup = (setupId) => {
    setSelectedSetupId(setupId)
    const found = setups.find((s) => s.id === setupId)
    if (found) {
      applySetup(found)
    }
  }

  // Select an existing experiment to view and edit its parameters
  const selectExperiment = (exp) => {
    setIsBatchMode(false)
    setSelectedExpId(exp.exps)
    setFormData({ ...exp })
    setIsEditing(true)
    setErrors({})
    setMessage(null)

    // Match experiment's 8 optical values against saved presets
    const matching = setups.find(
      (s) =>
        Number(s.ill) === Number(exp.ill) &&
        Number(s.intensity) === Number(exp.intensity) &&
        Number(s.pix_arr) === Number(exp.pix_arr) &&
        Number(s.exp_type) === Number(exp.exp_type) &&
        Number(s.ctr) === Number(exp.ctr) &&
        Number(s.fluo) === Number(exp.fluo) &&
        Number(s.lin) === Number(exp.lin) &&
        Number(s.axis) === Number(exp.axis),
    )
    setSelectedSetupId(matching ? matching.id : '')
  }

  // Reset form to create a new experiment, prefilled with default setup values
  const newExperiment = () => {
    setSelectedExpId(null)
    setIsEditing(false)
    setErrors({})
    setMessage(null)
    setBatchIdsInput('')
    setBatchPreview({ ids: [], invalidTokens: [], summary: '' })

    // Prepopulate with default setup if available
    const defaultSetup = setups.find((s) => s.is_default) || setups[0]
    if (defaultSetup) {
      setSelectedSetupId(defaultSetup.id)
      setFormData({
        exps: '',
        no_skip: true,
        ill: defaultSetup.ill,
        intensity: defaultSetup.intensity,
        pix_arr: defaultSetup.pix_arr,
        exp_type: defaultSetup.exp_type,
        ctr: defaultSetup.ctr,
        fluo: defaultSetup.fluo,
        lin: defaultSetup.lin,
        axis: defaultSetup.axis,
      })
    } else {
      setSelectedSetupId('')
      setFormData(DEFAULT_EXPERIMENT)
    }
  }

  // Update a form field and run live inline validation
  const updateField = (field, value) => {
    setFormData((prev) => ({ ...prev, [field]: value }))

    // Run live inline validation on the modified field
    const fieldError = validateExperimentField(field, value)
    setErrors((prev) => {
      const updated = { ...prev }
      if (fieldError) {
        updated[field] = fieldError
      } else {
        delete updated[field]
      }
      return updated
    })

    // If user modifies an optical field directly, mark setup as Custom / Modified
    if (field !== 'exps' && field !== 'no_skip') {
      setSelectedSetupId('')
    }
  }

  // Save current form values as a new setup (POST /api/setups)
  const saveCurrentAsSetup = async (name, isDefault = false) => {
    setSetupActionError(null)
    setSetupActionSuccess(null)
    const trimmed = (name || '').trim()
    if (!trimmed) {
      setSetupActionError('Please enter a setup name.')
      return false
    }

    // Prevent saving setup if optical parameters in the form are invalid
    const opticalErrors = ['ill', 'intensity', 'pix_arr']
      .map((f) => {
        const err = validateExperimentField(f, formData[f])
        return err ? `${f}: ${err}` : null
      })
      .filter(Boolean)

    if (opticalErrors.length > 0) {
      setSetupActionError(`Cannot save setup with invalid values: ${opticalErrors.join('; ')}`)
      return false
    }

    const payload = {
      name: trimmed,
      is_default: Boolean(isDefault),
      ill: Number(formData.ill),
      intensity: Number(formData.intensity),
      pix_arr: Number(formData.pix_arr),
      exp_type: Number(formData.exp_type),
      ctr: Number(formData.ctr),
      fluo: Number(formData.fluo),
      lin: Number(formData.lin),
      axis: Number(formData.axis),
    }

    try {
      const created = await createSetup(payload)
      await fetchSetups(true)
      setSelectedSetupId(created.id)
      setSetupActionSuccess(`Setup "${created.name}" saved successfully.`)
      return true
    } catch (err) {
      setSetupActionError(formatApiError(err, 'Failed to save setup.'))
      return false
    }
  }

  // Update or rename an existing setup (PUT /api/setups/{id})
  const editSetup = async (id, updatedFields) => {
    setSetupActionError(null)
    setSetupActionSuccess(null)

    const existing = setups.find((s) => s.id === id)
    const payload = {
      name: existing?.name ?? '',
      is_default: existing?.is_default ?? false,
      ill: existing?.ill ?? 14,
      intensity: existing?.intensity ?? 180,
      pix_arr: existing?.pix_arr ?? 1.041667,
      exp_type: existing?.exp_type ?? 1,
      ctr: existing?.ctr ?? 0,
      fluo: existing?.fluo ?? 0,
      lin: existing?.lin ?? 0,
      axis: existing?.axis ?? 0,
      ...updatedFields,
    }

    try {
      const updated = await updateSetup(id, payload)
      await fetchSetups(true)
      setSetupActionSuccess(`Setup "${updated.name}" updated.`)
      return true
    } catch (err) {
      setSetupActionError(formatApiError(err, 'Failed to update setup.'))
      return false
    }
  }

  // Delete a setup (DELETE /api/setups/{id})
  const deleteSavedSetup = async (id) => {
    setSetupActionError(null)
    setSetupActionSuccess(null)
    try {
      await deleteSetup(id)
      await fetchSetups(false)
      setSetupActionSuccess('Setup deleted.')
      return true
    } catch (err) {
      setSetupActionError(formatApiError(err, 'Failed to delete setup.'))
      return false
    }
  }

  // Set a setup as default
  const setDefaultSetup = async (setup) => {
    return editSetup(setup.id, {
      name: setup.name,
      is_default: true,
      ill: setup.ill,
      intensity: setup.intensity,
      pix_arr: setup.pix_arr,
      exp_type: setup.exp_type,
      ctr: setup.ctr,
      fluo: setup.fluo,
      lin: setup.lin,
      axis: setup.axis,
    })
  }

  // Import experiments from a legacy Clamidomoni_settings.txt file
  const handleImport = async (file) => {
    if (!file) return
    setTransferring(true)
    setMessage(null)
    try {
      const res = await importExperiments(file)
      const baseSummary = `Import completed: ${res.created} created, ${res.updated} updated, ${res.skipped_empty} skipped.`
      const lineErrors =
        res.errors?.length > 0
          ? ` Errors on lines: ${res.errors.map((e) => `${e.line} (${e.detail})`).join('; ')}.`
          : ''
      setMessage({
        type: res.errors?.length > 0 ? 'error' : 'success',
        text: `${baseSummary}${lineErrors}`,
      })
      fetchExperiments()
    } catch (err) {
      const fallback =
        err.status === 413
          ? 'File exceeds the 5 MB size limit.'
          : 'Failed to import settings file.'
      setMessage({
        type: 'error',
        text: typeof err.detail === 'string' ? err.detail : fallback,
      })
    } finally {
      setTransferring(false)
    }
  }

  // Export all registered experiments as Clamidomoni_settings.txt
  const handleExport = async () => {
    setTransferring(true)
    setMessage(null)
    try {
      await exportExperiments()
    } catch {
      setMessage({ type: 'error', text: 'Failed to export settings file.' })
    } finally {
      setTransferring(false)
    }
  }

  // Perform client-side validation before request dispatch
  const validateForm = () => {
    const newErrors = {}
    if (isBatchMode) {
      const { ids, invalidTokens, overLimit } =
        parseAndValidateExperimentIds(batchIdsInput)
      if (overLimit) {
        newErrors.exps = 'You can create at most 100 experiments at once'
      } else if (invalidTokens.length > 0) {
        newErrors.exps = `Invalid IDs or inverted ranges: ${invalidTokens.join(', ')}`
      } else if (ids.length === 0) {
        newErrors.exps =
          'Enter at least one experiment ID or range (e.g. 466-472)'
      }
    } else {
      const expsErr = validateExperimentField('exps', formData.exps)
      if (expsErr) newErrors.exps = expsErr
    }

    const opticalFields = ['ill', 'intensity', 'pix_arr']
    for (const field of opticalFields) {
      const err = validateExperimentField(field, formData[field])
      if (err) newErrors[field] = err
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  // Save single experiment (PUT /api/experiments/{id}) or batch (POST /api/experiments/batch)
  const save = async (e) => {
    e.preventDefault()
    setMessage(null)

    if (!validateForm()) return

    setLoading(true)
    const sharedFields = {
      exp_type: Number(formData.exp_type),
      ill: Number(formData.ill),
      intensity: Number(formData.intensity),
      pix_arr: Number(formData.pix_arr),
      no_skip: Boolean(formData.no_skip),
      ctr: Number(formData.ctr),
      fluo: Number(formData.fluo),
      lin: Number(formData.lin),
      axis: Number(formData.axis),
    }

    try {
      if (isBatchMode) {
        const { ids } = parseAndValidateExperimentIds(batchIdsInput)
        const res = await createExperimentsBatch({
          exp_ids: ids,
          ...sharedFields,
        })
        const count = res.created?.length ?? ids.length
        setMessage({
          type: 'success',
          text: `${count} experiment${count === 1 ? '' : 's'} registered successfully!`,
        })
        setBatchIdsInput('')
        setBatchPreview({ ids: [], invalidTokens: [], summary: '' })
        fetchExperiments()
      } else {
        const payload = { exps: Number(formData.exps), ...sharedFields }
        await saveExperiment(payload.exps, payload)
        setMessage({
          type: 'success',
          text: `Experiment ${payload.exps} saved.`,
        })
        setSelectedExpId(payload.exps)
        setIsEditing(true)
        fetchExperiments()
      }
    } catch (err) {
      if (err.status === 409 && Array.isArray(err.existing)) {
        const msg = `Already registered: ${err.existing.join(', ')}`
        setErrors((prev) => ({ ...prev, exps: msg }))
        setMessage({ type: 'error', text: msg })
      } else if (err.status === 422 && Array.isArray(err.detail)) {
        const backendErrors = {}
        err.detail.forEach((item) => {
          const field = item.loc?.[item.loc.length - 1]
          if (field) backendErrors[field] = item.msg
        })
        setErrors(backendErrors)
        setMessage({ type: 'error', text: 'The form has validation errors.' })
      } else {
        setMessage({
          type: 'error',
          text: err.detail || err.message || 'Error while saving.',
        })
      }
    } finally {
      setLoading(false)
    }
  }

  return {
    // Constants
    EXP_TYPES,
    CTR_OPTIONS,
    FLUO_OPTIONS,
    LIN_OPTIONS,
    AXIS_OPTIONS,
    // State & Setters
    experiments,
    selectedExpId,
    formData,
    loading,
    transferring,
    errors,
    message,
    isEditing,
    isBatchMode,
    batchIdsInput,
    batchPreview,
    setups,
    selectedSetupId,
    setupModalMode,
    openSaveSetupModal,
    openManageSetupsModal,
    closeSetupModal,
    setupActionError,
    setSetupActionError,
    setupActionSuccess,
    setSetupActionSuccess,
    // Actions
    setBatchMode,
    updateBatchIds,
    applySetup,
    onSelectSetup,
    saveCurrentAsSetup,
    editSetup,
    deleteSavedSetup,
    setDefaultSetup,
    selectExperiment,
    newExperiment,
    updateField,
    save,
    handleImport,
    handleExport,
    goBack: () => navigate('/processing'),
  }
}