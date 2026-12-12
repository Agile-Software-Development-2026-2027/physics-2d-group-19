import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  createBatch,
  createJob,
  getJob,
  precheckExperiments,
} from '../../api/client/client.js'
import { parseAndValidateExperimentIds } from '../../utility/splitExperimentID.js'

export type MachineType = 'microscope2d' | 'photonicsLab' | 'lightfield'
export type InputDataType = 'trajectories' | 'video'
export type ExperimentMode = 'single' | 'multiple'
export type PrecheckRow = {
  exp_id: number
  registered: boolean
  no_skip: boolean | null
  video: string | null
  trajectories: string | null
  illumination: string | null
  ready: boolean
  reason: string | null
}
// A video is an .avi or a TIF stack (US-36); trajectories are a .txt
export const MAIN_EXTENSIONS: Record<InputDataType, string[]> = {
  video: ['.avi', '.tif', '.tiff'],
  trajectories: ['.txt'],
}

export function isMainFileOk(name: string | undefined, kind: InputDataType): boolean {
  const lower = name?.toLowerCase() ?? ''
  return MAIN_EXTENSIONS[kind].some((extension) => lower.endsWith(extension))
}

// The precheck endpoint accepts at most 50 IDs
export const MAX_PRECHECK_IDS = 50

export type JobStatus = 'queued' | 'tracking' | 'analysis' | 'plots' | 'done' | 'error'

export const PHASES: Record<string, string> = {
  queued: 'Queued',
  tracking: 'Tracking the cells',
  analysis: 'Analysis',
  plots: 'Creating the plots',
}

export const MACHINES: { id: MachineType; label: string }[] = [
  { id: 'microscope2d', label: 'Microscope2D' },
  { id: 'photonicsLab', label: 'PhotonicsLab' },
  { id: 'lightfield', label: 'LightField' },
]

export function useProcessingPageModel(pollMs = 2000) {
  const navigate = useNavigate()

  const [experiment, setExperiment] = useState('')
  const [mode, setMode] = useState<ExperimentMode>('single')
  const [idsInput, setIdsInput] = useState('')
  const [precheckRows, setPrecheckRows] = useState<PrecheckRow[] | null>(null)
  const [checking, setChecking] = useState(false)
  const [starting, setStarting] = useState(false)
  const [kindDataInput, setKindDataInput] = useState<InputDataType>('trajectories')
  const [kindMachine, setKindMachine] = useState<MachineType>('microscope2d')

  const [mainFile, setMainFile] = useState<File | null>(null)
  const [illumination, setIllumination] = useState<File | null>(null)

  // Dynamic parameters from ParamsForm
  const [params, setParams] = useState<any>(null)
  const [paramsValid, setParamsValid] = useState(true)
  const [makeGif, setMakeGif] = useState(false)

  const [jobId, setJobId] = useState<string | null>(null)
  const [status, setStatus] = useState<JobStatus | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Derived validations
  const running = status !== null && status !== 'done' && status !== 'error'
  const mainExtensions = MAIN_EXTENSIONS[kindDataInput]
  const mainOk = isMainFileOk(mainFile?.name, kindDataInput)
  const illuminationName = illumination?.name.toLowerCase() ?? ''
  const illuminationOk = illuminationName.endsWith('.tif') || illuminationName.endsWith('.tiff')
  const canSubmit = Boolean(experiment.trim()) && mainOk && illuminationOk && paramsValid && !running

  const parsedIds = parseAndValidateExperimentIds(idsInput, MAX_PRECHECK_IDS)
  const idsError = parsedIds.overLimit
    ? parsedIds.summary
    : parsedIds.invalidTokens.length > 0
      ? `Not valid: ${parsedIds.invalidTokens.join(', ')}`
      : null
  const canCheck =
    parsedIds.ids.length > 0 && !idsError && !checking && !starting
  const readyIds = (precheckRows ?? [])
    .filter((r) => r.ready)
    .map((r) => r.exp_id)
  const canStartBatch =
    readyIds.length > 0 && paramsValid && !checking && !starting

  const handleIdsChange = (value: string) => {
    setIdsInput(value)
    // The table belongs to the IDs that were checked
    setPrecheckRows(null)
  }

  async function check() {
    if (!canCheck) return
    setError(null)
    setChecking(true)
    try {
      setPrecheckRows(await precheckExperiments(parsedIds.ids))
    } catch {
      setPrecheckRows(null)
      setError('Could not check the experiments.')
    } finally {
      setChecking(false)
    }
  }

  async function startBatch() {
    if (!canStartBatch) return
    setError(null)
    setStarting(true)
    try {
      const batch = await createBatch(readyIds, params, makeGif)
      navigate(`/batch/${batch.batch_id}`)
    } catch {
      setError('Could not start the batch.')
      setStarting(false)
    }
  }

  const handleParamsChange = (newParams: any, isValid: boolean) => {
    setParams(newParams)
    setParamsValid(isValid)
  }

  async function start() {
    if (!mainFile || !illumination || !paramsValid) return

    setError(null)
    setStatus('queued')
    const formData = new FormData()

    formData.append('exp_id', experiment.trim())
    formData.append(kindDataInput, mainFile)
    formData.append('illumination', illumination)
    formData.append('machine', kindMachine)
    if (params) {
      formData.append('params', JSON.stringify(params))
    }
    formData.append('make_gif', String(makeGif))

    try {
      const job = await createJob(formData)
      setJobId(job.job_id)
    } catch {
      setStatus(null)
      setError("Could not start the processing.")
    }
  }

  useEffect(() => {
    if (!jobId) return
    const timer = setInterval(async () => {
      try {
        const job = await getJob(jobId)
        setStatus(job.status)
        if (job.status === 'done') {
          clearInterval(timer)
          navigate(`/results/${jobId}`)
        } else if (job.status === 'error') {
          clearInterval(timer)
          setError(job.error)
        }
      } catch {
        clearInterval(timer)
        setStatus('error')
        setError("Processing status not available.")
      }
    }, pollMs)

    return () => clearInterval(timer)
  }, [jobId, pollMs, navigate])

  return {
    PHASES,
    MACHINES,
    experiment,
    setExperiment,
    mode,
    setMode,
    idsInput,
    handleIdsChange,
    idsError,
    summary: parsedIds.summary,
    precheckRows,
    checking,
    starting,
    canCheck,
    check,
    readyIds,
    canStartBatch,
    startBatch,
    kindDataInput,
    setKindDataInput,
    kindMachine,
    setKindMachine,
    mainFile,
    setMainFile,
    illumination,
    setIllumination,
    params,
    paramsValid,
    handleParamsChange,
    makeGif,
    setMakeGif,
    status,
    error,
    running,
    mainExtensions,
    mainOk,
    illuminationOk,
    canSubmit,
    start,
  }
}