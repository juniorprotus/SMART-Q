import { useState } from 'react'
import { loginStaff } from '../api/queueApi'

interface StaffLoginProps {
  onLogin: (
    token: string,
    role: string,
    assignedServiceIds: number[],
    fullName: string
  ) => void
}

export function StaffLogin({ onLogin }: StaffLoginProps) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      const data = await loginStaff(email, password)

      if (data.user.role !== 'staff' && data.user.role !== 'admin') {
        setError('This account does not have staff access. Please use Student Login.')
        setIsSubmitting(false)
        return
      }

      onLogin(
        data.access_token,
        data.user.role,
        data.user.assigned_service_ids,
        data.user.full_name
      )
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to sign in. Please try again.'
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">S</div>
          <div>
            <h2>SMART-Q</h2>
            <span>STAFF SIGN IN</span>
          </div>
        </div>
        <div className="sidebar-bottom">
          <p className="sidebar-footer">SMART-Q Staff Console · 2026</p>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div>
            <h1>Staff Sign In</h1>
          </div>
        </header>
        <section className="staff-service-bar" aria-label="Staff sign in">
          <div className="section-heading">
            <div>
              <span className="eyebrow">STAFF AUTHENTICATION</span>
              <h2>Sign in to the queue console</h2>
              <p>
                Enter your university staff email and password to access staff
                queue operations.
              </p>
            </div>
          </div>
          {error && (
            <div role="alert" className="error-message">{error}</div>
          )}
          <form onSubmit={handleSubmit} noValidate>
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="staff-email"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                University email
              </label>
              <input
                id="staff-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                style={{
                  width: '100%',
                  padding: '10px 14px',
                  border: '1px solid #d7e0ec',
                  borderRadius: 7,
                  fontSize: '12px',
                  boxSizing: 'border-box',
                }}
              />
            </div>
            <div style={{ marginBottom: 20 }}>
              <label
                htmlFor="staff-password"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Password
              </label>
              <input
                id="staff-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                style={{
                  width: '100%',
                  padding: '10px 14px',
                  border: '1px solid #d7e0ec',
                  borderRadius: 7,
                  fontSize: '12px',
                  boxSizing: 'border-box',
                }}
              />
            </div>
            <button
              type="submit"
              className="join-button"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </button>
          </form>
        </section>
      </main>
    </div>
  )
}
