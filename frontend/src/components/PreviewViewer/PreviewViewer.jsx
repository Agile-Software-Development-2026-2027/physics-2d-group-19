import { useEffect, useState } from 'react'
import {
  getFrameCount,
  getIlluminationRing,
  getRawFrameUrl,
  getVideoPreview,
} from '../../api/client/client.js'

// Wait this long after the last change before asking the backend for detection.
const DEBOUNCE_MS = 400

export function PreviewViewer({
  videoId,
  expId,
  filename,
  tracking,
  paramsValid = true,
}) {
  const [frame, setFrame] = useState(0)
  const [frameCount, setFrameCount] = useState(0)
  const [frameUrl, setFrameUrl] = useState(null)
  const [ring, setRing] = useState(null)
  const [preview, setPreview] = useState(null)
  const [detecting, setDetecting] = useState(false)

  // Prefer uploaded videoId when available; otherwise fall back to experiment-resolved video
  const sourceKey = videoId ? `v:${videoId}` : expId ? `e:${expId}` : null
  const [prevSourceKey, setPrevSourceKey] = useState(sourceKey)

  const diameter = tracking?.diameter
  const minmass = tracking?.minmass
  const backgroundMethod = tracking?.background_method

  // Reset slider and images during render whenever the video or experiment changes,
  // avoiding setState-in-effect and stale frames from the previous experiment.
  if (prevSourceKey !== sourceKey) {
    setPrevSourceKey(sourceKey)
    setDetecting(false)
    setFrame(0)
    setFrameCount(0)
    setFrameUrl(null)
    setPreview(null)
  }

  // Frame count: fetched once per video or experiment to set the slider max range.
  useEffect(() => {
    if (!sourceKey) return
    const source = videoId ? { videoId } : { expId }
    let active = true
    getFrameCount(source)
      .then((data) => {
        if (active) setFrameCount(data.frame_count)
      })
      .catch(() => {
        if (active) setFrameCount(0)
      })
    return () => {
      active = false
    }
  }, [sourceKey, videoId, expId])

  // Raw frame at the current slider index; previous blob URLs are revoked to avoid leaks.
  useEffect(() => {
    if (!sourceKey) return
    const source = videoId ? { videoId } : { expId }
    let active = true
    let url = null
    getRawFrameUrl(source, frame)
      .then((objectUrl) => {
        if (!active) {
          URL.revokeObjectURL(objectUrl)
          return
        }
        url = objectUrl
        setFrameUrl(objectUrl)
      })
      .catch(() => {
        if (active) setFrameUrl(null)
      })
    return () => {
      active = false
      if (url) URL.revokeObjectURL(url) // frees the previous frame's blob
    }
  }, [sourceKey, videoId, expId, frame])

  // Illumination ring: fetched once per experiment; center/radius fields can
  // be null when the illumination is linear (lin = 1).
  useEffect(() => {
    if (!expId) return
    let active = true
    getIlluminationRing(expId)
      .then((data) => {
        if (active) setRing(data)
      })
      .catch(() => {
        if (active) setRing(null)
      })
    return () => {
      active = false
    }
  }, [expId])

  // Cell markers: detection is slow (trackpy), so debounce until the slider stops moving.
  useEffect(() => {
    if (!sourceKey || !paramsValid) return
    const source = videoId ? { videoId } : { expId }
    let active = true
    const timer = setTimeout(async () => {
      setDetecting(true)
      try {
        const data = await getVideoPreview(source, {
          frame,
          diameter,
          minmass,
          background_method: backgroundMethod,
        })
        if (active) setPreview(data)
      } catch {
        if (active) setPreview(null)
      } finally {
        if (active) setDetecting(false)
      }
    }, DEBOUNCE_MS)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [sourceKey, videoId, expId, frame, diameter, minmass, backgroundMethod, paramsValid])

  return (
    <div className="space-y-3">
      {filename && (
        <p className="text-sm font-semibold text-text">File: {filename}</p>
      )}

      <div className="space-y-1">
        <label
          htmlFor="preview-frame"
          className="text-sm font-semibold text-text"
        >
          Frame {frame} of {Math.max(frameCount - 1, 0)}
        </label>
        <input
          id="preview-frame"
          type="range"
          min={0}
          max={Math.max(frameCount - 1, 0)}
          value={frame}
          onChange={(e) => setFrame(Number(e.target.value))}
          className="w-full accent-alga"
        />
      </div>

      <div className="relative max-w-xl mx-auto">
        {frameUrl && (
          <img
            src={frameUrl}
            alt={`Frame ${frame}`}
            className="w-full rounded-xl border border-border"
          />
        )}
        {/* The detection PNG is opaque: only show it for the current frame,
            so a stale one never hides the raw frame while scrubbing. */}
        {preview?.image && preview.frame === frame && (
          <img
            src={preview.image}
            alt={`Cells detected in frame ${preview.frame}`}
            className="absolute inset-0 h-full w-full"
          />
        )}
        {/* The ring mask is transparent: keep it on top of both layers. Without
            a raw frame it becomes the base layer so it keeps its height. */}
        {ring?.mask && (
          <img
            src={ring.mask}
            alt=""
            className={
              frameUrl
                ? 'absolute inset-0 h-full w-full'
                : 'w-full rounded-xl border border-border'
            }
          />
        )}
      </div>

      {detecting ? (
        <p className="text-sm text-text-muted animate-pulse">
          Detecting cells…
        </p>
      ) : (
        preview && (
          <p className="text-sm font-semibold text-text">
            {preview.cell_count} cells detected
          </p>
        )
      )}

      {!paramsValid && (
        <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
          Fix the parameters to update the preview.
        </p>
      )}
    </div>
  )
}