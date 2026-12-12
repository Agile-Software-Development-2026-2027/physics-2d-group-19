import { expect, test } from 'vitest'
import { isMainFileOk } from './ProcessingPage.model'

test('a video can be an .avi or a TIF stack, in any case', () => {
  for (const name of ['tAlgae49.avi', 'tAlgae49.tif', 'tAlgae49.tiff', 'STACK.TIF']) {
    expect(isMainFileOk(name, 'video')).toBe(true)
  }
  expect(isMainFileOk('tAlgae49.txt', 'video')).toBe(false)
  expect(isMainFileOk('tAlgae49.mp4', 'video')).toBe(false)
})

test('trajectories must be a .txt file', () => {
  expect(isMainFileOk('tAlgae49.txt', 'trajectories')).toBe(true)
  expect(isMainFileOk('tAlgae49.tif', 'trajectories')).toBe(false)
  expect(isMainFileOk(undefined, 'trajectories')).toBe(false)
})
