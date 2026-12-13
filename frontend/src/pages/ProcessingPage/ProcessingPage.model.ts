import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  createBatch,
  createJob,
  getJob,
  precheckExperiments,
  uploadVideo,
} from '../../api/client/client.js'
import { parseAndValidateExperimentIds } from '../../utility/splitExperimentID.js'

export type MachineType = 'microscope2d' | 'photonicsLab' | 'lightfield'
export type InputDataType = 'trajectories' | 'video'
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

  const [idsInput, setIdsInput] = useState('')
  const [precheckRows, setPrecheckRows] = useState<PrecheckRow[] | null>(null)
  const [checking, setChecking] = useState(false)
  const [starting, setStarting] = useState(false)
  const [kindDataInput, setKindDataInput] = useState<InputDataType>('trajectories')
  const [kindMachine, setKindMachine] = useState<MachineType>('microscope2d')

  const [mainFile, setMainFile] = useState<File | null>(null)
  const [uploadedVideoId, setUploadedVideoId] = useState<string | null>(null)
  const [illumination, setIllumination] = useState<File | null>(null)

  // Dynamic parameters from ParamsForm
  const [params, setParams] = useState<unknown>(null)
  const [paramsValid, setParamsValid] = useState(true)
  const [makeGif, setMakeGif] = useState(false)

  const [jobId, setJobId] = useState<string | null>(null)
  const [status, setStatus] = useState<JobStatus | null>(null)
  const [error, setError] = useState<string | null>(null)

  const parsedIds = parseAndValidateExperimentIds(idsInput, MAX_PRECHECK_IDS)
  const idsError = parsedIds.overLimit
    ? parsedIds.summary
    : parsedIds.invalidTokens.length > 0
      ? `Not valid: ${parsedIds.invalidTokens.join(', ')}`
      : null

  const summary =
    parsedIds.ids.length > 0 && !idsError
      ? `${parsedIds.ids.length} experiment${parsedIds.ids.length === 1 ? '' : 's'} will be analysed`
      : null

  const isSingle = parsedIds.ids.length === 1 && !idsError
  const isMultiple = parsedIds.ids.length > 1 && !idsError
  const singleExpId = isSingle ? parsedIds.ids[0] : null

  const running = status !== null && status !== 'done' && status !== 'error'
  const canCheck = parsedIds.ids.length > 0 && !idsError && !checking && !starting && !running

  const check = useCallback(async () => {
    if (parsedIds.ids.length === 0 || idsError) return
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
  }, [idsError, parsedIds.ids])

  // Auto-run precheck when valid experiment IDs are typed
  useEffect(() => {
    if (parsedIds.ids.length === 0 || idsError) {
      setPrecheckRows(null)
      return
    }
    let cancelled = false
    const timer = setTimeout(async () => {
      setChecking(true)
      try {
        const rows = await precheckExperiments(parsedIds.ids)
        if (!cancelled) setPrecheckRows(rows)
      } catch {
        if (!cancelled) setPrecheckRows(null)
      } finally {
        if (!cancelled) setChecking(false)
      }
    }, 300)

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsInput])

  // Single-experiment server-resolved assets
  const singleRow = isSingle
    ? (precheckRows?.find((r) => r.exp_id === singleExpId) ?? precheckRows?.[0] ?? null)
    : null
  const serverMainFile =
    kindDataInput === 'video'
      ? (singleRow?.video ?? null)
      : (singleRow?.trajectories ?? null)
  const serverIlluminationFile = singleRow?.illumination ?? null

  // Validations: valid when uploaded manually OR found automatically on workstation
  const mainExtensions = MAIN_EXTENSIONS[kindDataInput]
  const manualMainOk = isMainFileOk(mainFile?.name, kindDataInput)

  // Upload manually selected video so PreviewViewer can inspect frames and submit reuses video_id
  useEffect(() => {
    if (kindDataInput !== 'video' || !mainFile || !manualMainOk) {
      setUploadedVideoId(null)
      return
    }
    let cancelled = false
    setUploadedVideoId(null)
    uploadVideo(mainFile)
      .then((res) => {
        if (!cancelled) setUploadedVideoId(res.video_id)
      })
      .catch(() => {
        if (!cancelled) setUploadedVideoId(null)
      })
    return () => {
      cancelled = true
    }
  }, [kindDataInput, mainFile, manualMainOk])

  const mainOk = manualMainOk || (!mainFile && Boolean(serverMainFile))

  const illuminationName = illumination?.name.toLowerCase() ?? ''
  const manualIlluminationOk =
    illuminationName.endsWith('.tif') || illuminationName.endsWith('.tiff')
  const illuminationOk =
    manualIlluminationOk || (!illumination && Boolean(serverIlluminationFile))

  const readyIds = (precheckRows ?? []).filter((r) => r.ready).map((r) => r.exp_id)

  const canSubmit = isSingle
    ? mainOk && illuminationOk && paramsValid && !running && !starting
    : isMultiple
      ? readyIds.length > 0 && paramsValid && !checking && !starting && !running
      : false

  const handleIdsChange = (value: string) => {
    setIdsInput(value)
    setPrecheckRows(null)
    setMainFile(null)
    setIllumination(null)
    setUploadedVideoId(null)
    setError(null)
  }

  const handleParamsChange = (newParams: unknown, isValid: boolean) => {
    setParams(newParams)
    setParamsValid(isValid)
  }

  async function submit() {
    if (!canSubmit) return

    if (isSingle && singleExpId !== null) {
      setError(null)
      setStatus('queued')
      const formData = new FormData()

      formData.append('exp_id', String(singleExpId))
      if (kindDataInput === 'video' && uploadedVideoId) {
        formData.append('video_id', uploadedVideoId)
      } else if (mainFile) {
        formData.append(kindDataInput, mainFile)
      }
      if (illumination) {
        formData.append('illumination', illumination)
      }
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
        setError('Could not start the processing.')
      }
      return
    }

    if (isMultiple) {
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
        setError('Processing status not available.')
      }
    }, pollMs)

    return () => clearInterval(timer)
  }, [jobId, pollMs, navigate])

  return {
    PHASES,
    MACHINES,
    idsInput,
    handleIdsChange,
    idsError,
    summary,
    isSingle,
    isMultiple,
    singleExpId,
    singleRow,
    serverMainFile,
    serverIlluminationFile,
    precheckRows,
    checking,
    starting,
    canCheck,
    check,
    readyIds,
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
    submit,
    uploadedVideoId,
  }
}