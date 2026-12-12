import { Link } from 'react-router-dom'
import { PreviewViewer } from '../../components/PreviewViewer/PreviewViewer.jsx'
import { ParamsForm } from '../../components/ParamsForm/ParamsForm.jsx'
import { useProcessingPageModel } from './ProcessingPage.model'

export function ProcessingPage({ pollMs = 2000 }) {
  const model = useProcessingPageModel(pollMs)

  return (
    <div className="p-6 max-w-5xl mx-auto my-6 space-y-6">
      {/* 1. SELETTORE MACCHINA */}
      <fieldset className="space-y-1.5">
        <legend className="text-sm font-semibold text-text">
          Select the microscope used
        </legend>
        <div className="inline-flex p-1 bg-bg border border-border rounded-xl w-full">
          {model.MACHINES.map(({ id, label }) => (
            <label
              key={id}
              className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                model.kindMachine === id
                  ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                  : 'text-text-muted hover:text-text'
              }`}
            >
              <input
                type="radio"
                name="kindMachine"
                checked={model.kindMachine === id}
                onChange={() => model.setKindMachine(id)}
                className="sr-only"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      {/* CARD FORM ELABORAZIONE */}
      <div className="p-6 md:p-8 bg-surface border border-border rounded-2xl shadow-sm text-left space-y-6">
        {/* 2. SELETTORE TIPO INPUT ANALISI */}
        <fieldset className="space-y-1.5">
          <legend className="text-sm font-semibold text-text">
            What do you want to analyse?
          </legend>
          <div className="inline-flex p-1 bg-bg border border-border rounded-xl w-full">
            <label
              className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                model.kindDataInput === 'trajectories'
                  ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                  : 'text-text-muted hover:text-text'
              }`}
            >
              <input
                type="radio"
                name="kindDataInput"
                checked={model.kindDataInput === 'trajectories'}
                onChange={() => model.setKindDataInput('trajectories')}
                className="sr-only"
              />
              Trajectories
            </label>

            <label
              className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                model.kindDataInput === 'video'
                  ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                  : 'text-text-muted hover:text-text'
              }`}
            >
              <input
                type="radio"
                name="kindDataInput"
                checked={model.kindDataInput === 'video'}
                onChange={() => model.setKindDataInput('video')}
                className="sr-only"
              />
              Video
            </label>
          </div>
        </fieldset>

        {/* 3. SINGLE / MULTIPLE + CAMPO ESPERIMENTO */}
        <fieldset className="space-y-1.5">
          <legend className="text-sm font-semibold text-text">
            How many experiments?
          </legend>
          <div className="inline-flex p-1 bg-bg border border-border rounded-xl w-full">
            {[
              { id: 'single', label: 'Single' },
              { id: 'multiple', label: 'Multiple' },
            ].map(({ id, label }) => (
              <label
                key={id}
                className={`flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
                  model.mode === id
                    ? 'bg-surface text-alga shadow-xs font-semibold border border-border/50'
                    : 'text-text-muted hover:text-text'
                }`}
              >
                <input
                  type="radio"
                  name="experimentMode"
                  checked={model.mode === id}
                  onChange={() => model.setMode(id)}
                  className="sr-only"
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>

        {model.mode === 'single' ? (
          <div className="relative space-y-2">
            <div className="flex justify-between items-center">
              <label
                htmlFor="experiment-input"
                className="text-sm font-semibold text-text"
              >
                Experiment number
              </label>
              <Link
                to="/experiment"
                className="text-xs font-semibold text-alga hover:underline flex items-center gap-1"
              >
                Manage experiments →
              </Link>
            </div>

            <input
              id="experiment-input"
              type="text"
              placeholder="E.g. 49"
              value={model.experiment}
              onChange={(e) => model.setExperiment(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-border bg-bg text-text font-normal focus:outline-none focus:ring-2 focus:ring-alga/50 focus:border-alga transition-all"
            />
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex justify-between items-center">
              <label
                htmlFor="experiment-ids-input"
                className="text-sm font-semibold text-text"
              >
                Experiment numbers
              </label>
              <Link
                to="/experiment"
                className="text-xs font-semibold text-alga hover:underline flex items-center gap-1"
              >
                Manage experiments →
              </Link>
            </div>

            <div className="flex gap-2">
              <input
                id="experiment-ids-input"
                type="text"
                placeholder="E.g. 49, 51-55, 60"
                value={model.idsInput}
                onChange={(e) => model.handleIdsChange(e.target.value)}
                className="flex-1 px-4 py-2.5 rounded-xl border border-border bg-bg text-text font-normal focus:outline-none focus:ring-2 focus:ring-alga/50 focus:border-alga transition-all"
              />
              <button
                type="button"
                onClick={model.check}
                disabled={!model.canCheck}
                className="px-5 py-2.5 rounded-xl font-semibold text-white bg-alga hover:bg-alga-hover shadow-xs transition-all duration-150 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                {model.checking ? 'Checking…' : 'Check'}
              </button>
            </div>

            {model.idsError ? (
              <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
                {model.idsError}
              </p>
            ) : (
              model.summary && (
                <p className="text-xs text-text-muted">{model.summary}</p>
              )
            )}

            {model.precheckRows && (
              <div className="overflow-x-auto border border-border rounded-xl">
                <table className="w-full text-sm text-left">
                  <thead className="bg-bg text-text-muted">
                    <tr>
                      <th className="px-3 py-2 font-semibold">ID</th>
                      <th className="px-3 py-2 font-semibold">Status</th>
                      <th className="px-3 py-2 font-semibold">Files found</th>
                      <th className="px-3 py-2 font-semibold">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {model.precheckRows.map((row) => {
                      const files = [
                        row.video,
                        row.trajectories,
                        row.illumination,
                      ].filter(Boolean)
                      return (
                        <tr
                          key={row.exp_id}
                          className={`border-t border-border ${
                            row.ready
                              ? 'text-text'
                              : 'text-text-muted opacity-60'
                          }`}
                        >
                          <td className="px-3 py-2 font-semibold">
                            {row.exp_id}
                          </td>
                          <td className="px-3 py-2">
                            {row.ready ? 'Ready' : 'Not ready'}
                          </td>
                          <td className="px-3 py-2">
                            {files.length ? files.join(', ') : '—'}
                          </td>
                          <td className="px-3 py-2">{row.reason ?? '—'}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* 4. FILE CARICATI E PARAMETRI */}
        <div className="pt-2">
          {/* FILE PRINCIPALE (solo in Single) */}
          {model.mode === 'single' && (
            <div className="mb-8 pb-7 border-b border-border">
              <div className="p-5 rounded-2xl border-2 border-dashed border-alga/40 bg-alga-light/15 hover:border-alga transition-colors space-y-3">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="main-file-input"
                    className="text-base font-bold text-text cursor-pointer flex items-center gap-2"
                  >
                    {model.kindDataInput === 'video'
                      ? 'Upload video (*.avi)'
                      : 'Upload trajectories (*.txt)'}
                  </label>
                </div>

                <input
                  id="main-file-input"
                  type="file"
                  accept={model.mainExtension}
                  onChange={(e) => model.setMainFile(e.target.files[0] ?? null)}
                  className="block w-full text-sm text-text-muted border border-border rounded-xl bg-surface cursor-pointer file:mr-4 file:py-3 file:px-5 file:rounded-l-xl file:border-0 file:text-sm file:font-semibold file:bg-alga file:text-white hover:file:bg-alga-hover transition-all"
                />

                {model.mainFile && !model.mainOk && (
                  <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
                    The file must be {model.mainExtension}
                  </p>
                )}
              </div>
            </div>
          )}

          <div className="space-y-5">
            {model.mode === 'single' && model.kindDataInput === 'video' && (
              <PreviewViewer
                videoId={model.video?.video_id}
                expId={model.experiment}
                filename={model.mainFile?.name}
                tracking={model.params?.tracking}
                paramsValid={model.paramsValid}
              />
            )}

            {/* SEZIONE PARAMETRI DINAMICI (US-19) */}
            <ParamsForm
              kindDataInput={model.kindDataInput}
              showIllumination={model.mode === 'single'}
              onChange={model.handleParamsChange}
              onIlluminationChange={model.setIllumination}
              disabled={model.running}
            />

            {/* GIF delle traiettorie (US-24) */}
            <label className="flex items-center gap-2 text-sm font-semibold text-text cursor-pointer">
              <input
                type="checkbox"
                checked={model.makeGif}
                onChange={(e) => model.setMakeGif(e.target.checked)}
                className="w-4 h-4 accent-alga cursor-pointer"
              />
              Generate trajectory GIF
              <span className="font-normal text-text-muted">
                (takes longer)
              </span>
            </label>

            {/* Pulsante Avvia */}
            <div className="pt-4">
              <button
                type="button"
                onClick={
                  model.mode === 'single' ? model.start : model.startBatch
                }
                disabled={
                  model.mode === 'single'
                    ? !model.canSubmit
                    : !model.canStartBatch
                }
                className="w-full py-3 px-6 rounded-xl font-semibold text-white bg-alga hover:bg-alga-hover shadow-xs transition-all duration-150 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer flex items-center justify-center gap-2"
              >
                {(model.running || model.starting) && (
                  <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                )}
                {model.mode === 'single'
                  ? 'Start'
                  : `Start ${model.readyIds.length} experiment${model.readyIds.length === 1 ? '' : 's'}`}
              </button>
            </div>

            {/* Fasi e Errori */}
            {model.running && (
              <div className="flex items-center gap-3 p-4 rounded-xl bg-alga-light/50 border border-alga/20 text-alga font-medium text-sm animate-pulse">
                <span className="w-2.5 h-2.5 rounded-full bg-alga animate-ping" />
                {model.PHASES[model.status] ?? model.status}
              </div>
            )}

            {model.error && (
              <p
                role="alert"
                className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-600 dark:text-red-400 text-sm font-medium"
              >
                {model.error}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
