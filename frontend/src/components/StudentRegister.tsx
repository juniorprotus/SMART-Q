import { useState } from 'react'
import { registerStudent } from '../api/queueApi'

interface StudentRegisterProps {
  onRegister: () => void
}

export function StudentRegister({ onRegister }: StudentRegisterProps) {
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [universityId, setUniversityId] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)

    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      setIsSubmitting(false)
      return
    }

    try {
      await registerStudent({
        email,
        full_name: fullName,
        university_id: universityId,
        password,
        confirm_password: confirmPassword,
      })
      onRegister()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to create account. Please try again.'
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
            <h1>Student Registration</h1>
          </div>
        </header>
        <section className="staff-service-bar" aria-label="Student registration">
          <div className="section-heading">
            <div>
              <span className="eyebrow">STUDENT AUTHENTICATION</span>
              <h2>Create your account</h2>
              <p>
                Register with your university email and student registration
                number to access the student portal.
              </p>
            </div>
          </div>
          {error && (
            <div role="alert" className="error-message">{error}</div>
          )}
          <form onSubmit={handleSubmit} noValidate>
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="register-full-name"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Full name
              </label>
              <input
                id="register-full-name"
                type="text"
                autoComplete="name"
                required
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
                placeholder="Jane Doe"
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
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="register-university-id"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Student registration number
              </label>
              <input
                id="register-university-id"
                type="text"
                autoComplete="username"
                required
                value={universityId}
                onChange={(event) => setUniversityId(event.target.value)}
                placeholder="STU2026001"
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
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="register-email"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                University email
              </label>
              <input
                id="register-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="jane.doe@university.edu"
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
            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="register-password"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Password (min 8 chars)
              </label>
              <input
                id="register-password"
                type="password"
                autoComplete="new-password"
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
            <div style={{ marginBottom: 20 }}>
              <label
                htmlFor="register-confirm-password"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Confirm password
              </label>
              <input
                id="register-confirm-password"
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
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
              {isSubmitting ? 'Creating account...' : 'Create Account'}
            </button>
          </form>
          <p style={{ marginTop: 16, textAlign: 'center', fontSize: '12px', color: '#8290a4' }}>
            Already have an account?{' '}
            <a
              href="#login"
              onClick={(event) => {
                event.preventDefault()
                onRegister()
              }}
              style={{ color: '#126b4e', fontWeight: 700, textDecoration: 'underline', cursor: 'pointer' }}
            >
              Sign in
            </a>
          </p>
        </section>
      </main>
    </div>
  )
}
