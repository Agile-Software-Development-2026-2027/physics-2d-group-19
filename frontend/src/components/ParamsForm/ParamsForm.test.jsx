import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ParamsForm } from './ParamsForm.jsx'

describe('ParamsForm tracking engine', () => {
  it('defaults to the classic engine and sends the choice with the params', async () => {
    const onChange = vi.fn()
    render(<ParamsForm onChange={onChange} />)

    const select = await screen.findByLabelText('Tracking engine')
    expect(select).toHaveValue('classic')
    expect(onChange.mock.lastCall[0].tracking.engine).toBe('classic')

    await userEvent.selectOptions(select, 'deep_learning')

    expect(select).toHaveValue('deep_learning')
    expect(onChange.mock.lastCall[0].tracking.engine).toBe('deep_learning')
    expect(onChange.mock.lastCall[1]).toBe(true)
  })

  it('shows the engine only once, outside the Tracking group', async () => {
    render(<ParamsForm />)
    await screen.findByLabelText('Tracking engine')
    expect(document.getElementById('param-tracking-engine')).toBeInTheDocument()
    expect(screen.queryByLabelText('engine')).not.toBeInTheDocument()
  })

  it('hides the engine when the input is trajectories', async () => {
    render(<ParamsForm kindDataInput="trajectories" />)
    await screen.findByText('Experiment parameters.')
    expect(screen.queryByLabelText('Tracking engine')).not.toBeInTheDocument()
  })
})
