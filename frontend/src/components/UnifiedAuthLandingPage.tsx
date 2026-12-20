interface UnifiedAuthLandingPageProps {
  onNavigateToStudentLogin: () => void
  onNavigateToStudentRegister: () => void
  onNavigateToStaffLogin: () => void
  onNavigateToAdminLogin: () => void
}

export function UnifiedAuthLandingPage({
  onNavigateToStudentLogin,
  onNavigateToStudentRegister,
  onNavigateToStaffLogin,
  onNavigateToAdminLogin,
}: UnifiedAuthLandingPageProps) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">S</div>
          <div>
            <h2>SMART-Q</h2>
            <span>UNIVERSITY QUEUE MANAGEMENT</span>
          </div>
        </div>
        <div className="sidebar-bottom">
          <p className="sidebar-footer">SMART-Q · 2026</p>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div>
            <h1>SMART-Q</h1>
            <span className="eyebrow">University Queue Management System</span>
          </div>
        </header>
        <section className="staff-service-bar" aria-label="Account type selection">
          <div className="section-heading">
            <div>
              <span className="eyebrow">WELCOME</span>
              <h2>Select your account type</h2>
              <p>
                Choose the portal that matches your role at the university.
              </p>
            </div>
          </div>

          <div className="account-type-grid">
            <div className="account-card">
              <div className="account-card-icon">🎓</div>
              <div className="account-card-info">
                <h3>Student</h3>
                <p>Join a queue and track your ticket</p>
              </div>
              <div className="account-card-actions">
                <button
                  type="button"
                  className="join-button"
                  onClick={onNavigateToStudentLogin}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  className="join-button register-button"
                  onClick={onNavigateToStudentRegister}
                >
                  Register
                </button>
              </div>
              <p className="account-card-note">
                Registration available to new students.
              </p>
            </div>

            <div className="account-card">
              <div className="account-card-icon">👨‍💼</div>
              <div className="account-card-info">
                <h3>Staff</h3>
                <p>Manage service queues</p>
              </div>
              <div className="account-card-actions">
                <button
                  type="button"
                  className="join-button"
                  onClick={onNavigateToStaffLogin}
                >
                  Sign In
                </button>
              </div>
              <p className="account-card-note">
                Accounts created by the administrator.
              </p>
            </div>

            <div className="account-card">
              <div className="account-card-icon">👨‍💼</div>
              <div className="account-card-info">
                <h3>Administrator</h3>
                <p>Manage staff and assignments</p>
              </div>
              <div className="account-card-actions">
                <button
                  type="button"
                  className="join-button"
                  onClick={onNavigateToAdminLogin}
                >
                  Sign In
                </button>
              </div>
              <p className="account-card-note">
                Accounts created by the administrator.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
