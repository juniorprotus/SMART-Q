import { useCallback, useState } from 'react'
import { StaffAccounts } from './StaffAccounts'
import { ServiceAssignments } from './ServiceAssignments'
import { ServicesView } from './ServicesView'

type AdminSection = 'staff' | 'assignments' | 'services'

interface AdministratorDashboardProps {
  onStaffLogout: () => void
  onNavigate: (
    path: '/' | '/staff' | '/login/student' | '/register' | '/login/staff'
  ) => void
  fullName: string
}

export function AdministratorDashboard({
  onStaffLogout,
  onNavigate,
  fullName,
}: AdministratorDashboardProps) {
  const [activeSection, setActiveSection] = useState<AdminSection>('staff')

  const goTo = useCallback((section: AdminSection) => {
    setActiveSection(section)
  }, [])

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">S</div>
          <div>
            <h2>SMART-Q</h2>
            <span>ADMINISTRATOR CONSOLE</span>
          </div>
        </div>

        <div className="nav-label">ADMIN MENU</div>

        <nav className="navigation">
          <button
            type="button"
            className={`nav-item${
              activeSection === 'staff' ? ' active' : ''
            }`}
            onClick={() => goTo('staff')}
          >
            <span>👥</span> Staff Accounts
          </button>
          <button
            type="button"
            className={`nav-item${
              activeSection === 'assignments' ? ' active' : ''
            }`}
            onClick={() => goTo('assignments')}
          >
            <span>🔗</span> Service Assignments
          </button>
          <button
            type="button"
            className={`nav-item${
              activeSection === 'services' ? ' active' : ''
            }`}
            onClick={() => goTo('services')}
          >
            <span>🏢</span> Services
          </button>
        </nav>

        <div className="nav-label nav-label-portal">PORTALS</div>

        <nav className="navigation">
          <a
            className="nav-item"
            href="/"
            onClick={(event) => {
              event.preventDefault()
              onNavigate('/')
            }}
          >
            <span>←</span> Student Dashboard
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="help-card">
            <strong>Role-Based Access Control</strong>
            <p>
              Administrators manage staff accounts, service assignments, and
              service visibility. Staff can only access services they are
              assigned to.
            </p>
          </div>
          <button
            type="button"
            className="secondary-button"
            onClick={onStaffLogout}
            style={{ width: '100%', marginTop: 10 }}
          >
            Sign out
          </button>
          <p className="sidebar-footer">SMART-Q Staff Console · 2026</p>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Administrator / Queue Management</span>
            <h1>Administrator Console</h1>
          </div>
          <div className="profile">
            <div className="avatar">ADM</div>
            <div>
              <strong>Administrator</strong>
              <span>Welcome, {fullName}</span>
            </div>
          </div>
        </header>

        {activeSection === 'staff' && (
          <StaffAccounts onStaffLogout={onStaffLogout} />
        )}
        {activeSection === 'assignments' && (
          <ServiceAssignments onStaffLogout={onStaffLogout} />
        )}
        {activeSection === 'services' && (
          <ServicesView onStaffLogout={onStaffLogout} />
        )}
      </main>
    </div>
  )
}
