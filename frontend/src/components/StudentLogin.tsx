import { useState } from 'react'
import { loginStudent } from '../api/queueApi'

interface StudentLoginProps {
  onLogin: (
    token: string,
    role: string,
    fullName: string,
    userId: number
  ) => void
  onNavigateToLanding: () => void
}

export function StudentLogin({
  onLogin,
  onNavigateToLanding,
}: StudentLoginProps) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      const data = await loginStudent(email, password)

      if (data.user.role !== 'student') {
        setError('This account does not have student access. Please use Staff Login.')
        setIsSubmitting(false)
        return
      }

      onLogin(
        data.access_token,
        data.user.role,
        data.user.full_name,
        data.user.id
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
            <span>STUDENT PORTAL</span>
          </div>
        </div>
        <div className="sidebar-bottom">
          <p className="sidebar-footer">SMART-Q Prototype · 2026</p>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div>
            <h1>Student Sign In</h1>
          </div>
        </header>
        <section className="staff-service-bar" aria-label="Student sign in">
          <div className="section-heading">
            <div>
              <span className="eyebrow">STUDENT AUTHENTICATION</span>
              <h2>Sign in to the student portal</h2>
              <p>
                Enter your university email and password to join a queue and
                track your ticket.
              </p>
            </div>
          </div>
          {error && (
            <div role="alert" className="error-message">{error}</div>
          )}
          <form onSubmit={handleSubmit} noValidate>
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="student-email"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                University email
              </label>
              <input
                id="student-email"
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
                htmlFor="student-password"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Password
              </label>
              <input
                id="student-password"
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
          <p style={{ marginTop: 16, textAlign: 'center', fontSize: '12px', color: '#8290a4' }}>
            New to SMART-Q?{' '}
            <a
              href="#register"
              onClick={(event) => {
                event.preventDefault()
                onNavigateToLanding()
              }}
              style={{ color: '#126b4e', fontWeight: 700, textDecoration: 'underline', cursor: 'pointer' }}
            >
              Register an account
            </a>
          </p>
        </section>
      </main>
    </div>
  )
}
