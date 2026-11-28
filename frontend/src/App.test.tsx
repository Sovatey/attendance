import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from './App'

describe('employee attendance screen', () => {
  it('shows the two primary attendance actions in English', () => {
    render(<MemoryRouter initialEntries={['/attendance']}><App /></MemoryRouter>)
    expect(screen.getByRole('heading', { name: 'Employee Attendance' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /CHECK IN/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: /CHECK OUT/i })).toBeTruthy()
  })
})
