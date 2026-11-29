export const MAX_BATCH_IDS = 100

export function parseExperimentIds(input) {
  if (!input || !input.trim()) return []
  const parts = input.split(',')
  const resultSet = new Set()

  parts.forEach((part) => {
    const trimmed = part.trim()
    if (!trimmed) return

    const rangeMatch = trimmed.match(/^(\d+)\s*-\s*(\d+)$/)
    if (rangeMatch) {
      const start = parseInt(rangeMatch[1], 10)
      const end = parseInt(rangeMatch[2], 10)
      if (!isNaN(start) && !isNaN(end) && start <= end) {
        for (let i = start; i <= end; i++) {
          resultSet.add(String(i))
        }
      } else {
        resultSet.add(trimmed)
      }
    } else {
      resultSet.add(trimmed)
    }
  })

  return Array.from(resultSet)
}

function formatCompactRanges(sortedIds) {
  if (sortedIds.length === 0) return ''
  const ranges = []
  let start = sortedIds[0]
  let prev = sortedIds[0]

  for (let i = 1; i < sortedIds.length; i++) {
    const curr = sortedIds[i]
    if (curr === prev + 1) {
      prev = curr
    } else {
      ranges.push(start === prev ? `${start}` : `${start}–${prev}`)
      start = curr
      prev = curr
    }
  }
  ranges.push(start === prev ? `${start}` : `${start}–${prev}`)
  return ranges.join(', ')
}

export function parseAndValidateExperimentIds(input, maxIds = MAX_BATCH_IDS) {
  if (!input || !input.trim()) {
    return { ids: [], invalidTokens: [], overLimit: false, summary: '' }
  }

  const idSet = new Set()
  const invalidTokens = []
  let overLimit = false

  for (const part of input.split(',')) {
    const trimmed = part.trim()
    if (!trimmed) continue

    const rangeMatch = trimmed.match(/^(\d+)\s*-\s*(\d+)$/)
    if (rangeMatch) {
      const start = Number(rangeMatch[1])
      const end = Number(rangeMatch[2])
      if (start > end) {
        invalidTokens.push(trimmed)
        continue
      }
      if (end - start + 1 > maxIds) {
        overLimit = true
        break
      }
      for (let i = start; i <= end; i++) {
        idSet.add(i)
        if (idSet.size > maxIds) {
          overLimit = true
          break
        }
      }
      if (overLimit) break
    } else if (/^\d+$/.test(trimmed)) {
      idSet.add(Number(trimmed))
      if (idSet.size > maxIds) {
        overLimit = true
        break
      }
    } else {
      invalidTokens.push(trimmed)
    }
  }

  if (overLimit) {
    return {
      ids: [],
      invalidTokens,
      overLimit: true,
      summary: `Limit exceeded: at most ${maxIds} experiments can be created at once.`,
    }
  }

  const ids = Array.from(idSet).sort((a, b) => a - b)
  const summary =
    ids.length > 0 && invalidTokens.length === 0
      ? `${ids.length} experiment${ids.length === 1 ? '' : 's'} will be created: ${formatCompactRanges(ids)}`
      : ''

  return { ids, invalidTokens, overLimit: false, summary }
}
