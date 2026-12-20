import { useCallback, useEffect, useState } from 'react'
import { StaffDashboard } from './components/StaffDashboard'
import { StaffLogin } from './components/StaffLogin'
import { AdministratorDashboard } from './components/AdministratorDashboard'
import { StudentDashboard } from './components/StudentDashboard'
import { StudentLogin } from './components/StudentLogin'
import { StudentRegister } from './components/StudentRegister'
import { UnifiedAuthLandingPage } from './components/UnifiedAuthLandingPage'
import {
  clearStaffAssignedServiceIds,
  clearStaffRole,
  clearStaffToken,
  clearStudentRole,
  clearStudentToken,
  getStoredStaffAssignedServiceIds,
  getStoredStaffRole,
  getStoredStaffToken,
  getStoredStudentRole,
  getStoredStudentToken,
  storeStaffAssignedServiceIds,
  storeStaffRole,
  storeStaffToken,
  storeStudentRole,
  storeStudentToken,
} from './api/queueApi'
import './App.css'

type AppRoute =
  | '/'
  | '/login/student'
  | '/register'
  | '/login/staff'
  | '/staff'

function getRouteFromLocation(): AppRoute {
  const normalized = window.location.pathname.replace(/\/+$/, '') || '/'
  if (normalized === '/staff') return '/staff'
  if (normalized === '/register') return '/register'
  if (normalized === '/login/student') return '/login/student'
  if (normalized === '/login/staff') return '/login/staff'
  return '/'
}

function App() {
  const [route, setRoute] = useState<AppRoute>(getRouteFromLocation)
  const [staffToken, setStaffToken] = useState<string | null>(() =>
    getStoredStaffToken()
  )
  const [staffRole, setStaffRole] = useState<string | null>(() =>
    getStoredStaffRole()
  )
  const [staffAssignedServiceIds, setStaffAssignedServiceIds] = useState<
    number[]
  >(() => getStoredStaffAssignedServiceIds())
  const [studentToken, setStudentToken] = useState<string | null>(() =>
    getStoredStudentToken()
  )
  const [studentRole, setStudentRole] = useState<string | null>(() =>
    getStoredStudentRole()
  )

  useEffect(() => {
    function handlePopState() {
      setRoute(getRouteFromLocation())
    }
    window.addEventListener('popstate', handlePopState)
    return () => {
      window.removeEventListener('popstate', handlePopState)
    }
  }, [])

  const navigate = useCallback((target: AppRoute) => {
    if (getRouteFromLocation() !== target) {
      window.history.pushState({}, '', target)
    }
    setRoute(target)
    window.scrollTo({ top: 0 })
  }, [])

  const handleStaffLogin = useCallback(
    (token: string, role: string, assignedServiceIds: number[]) => {
      storeStaffToken(token)
      storeStaffRole(role)
      storeStaffAssignedServiceIds(assignedServiceIds)
      setStaffToken(token)
      setStaffRole(role)
      setStaffAssignedServiceIds(assignedServiceIds)
      navigate('/staff')
    },
    [navigate]
  )

  const handleStaffLogout = useCallback(() => {
    clearStaffToken()
    clearStaffRole()
    clearStaffAssignedServiceIds()
    setStaffToken(null)
    setStaffRole(null)
    setStaffAssignedServiceIds([])
  }, [])

  const handleStudentLogin = useCallback(
    (token: string, role: string) => {
      storeStudentToken(token)
      storeStudentRole(role)
      setStudentToken(token)
      setStudentRole(role)
    },
    []
  )

  const handleNavigateToRegister = useCallback(() => {
    navigate('/register')
  }, [navigate])

  const handleNavigateToStudentLogin = useCallback(() => {
    navigate('/login/student')
  }, [navigate])

  const handleNavigateToStaffLogin = useCallback(() => {
    navigate('/login/staff')
  }, [navigate])

  const handleNavigateToAdminLogin = useCallback(() => {
    navigate('/login/staff')
  }, [navigate])

  const handleStudentRegister = useCallback(() => {
    navigate('/login/student')
  }, [navigate])

  const handleStudentLogout = useCallback(() => {
    clearStudentToken()
    clearStudentRole()
    setStudentToken(null)
    setStudentRole(null)
  }, [])

  if (route === '/staff') {
    if (studentToken && studentRole === 'student') {
      navigate('/')
      return null
    }
    if (!staffToken) {
      return <StaffLogin onLogin={handleStaffLogin} />
    }
    if (staffRole === 'admin') {
      return (
        <AdministratorDashboard
          onStaffLogout={handleStaffLogout}
          onNavigate={navigate}
        />
      )
    }
    return (
      <StaffDashboard
        onStaffLogout={handleStaffLogout}
        onNavigate={navigate}
        assignedServiceIds={staffAssignedServiceIds}
      />
    )
  }

  if (route === '/login/staff') {
    return <StaffLogin onLogin={handleStaffLogin} />
  }

  if (route === '/login/student') {
    if (studentToken && studentRole === 'student') {
      navigate('/')
      return null
    }
    return (
      <StudentLogin
        onLogin={handleStudentLogin}
        onNavigateToLanding={handleNavigateToRegister}
      />
    )
  }

  if (route === '/register') {
    return <StudentRegister onRegister={handleStudentRegister} />
  }

  // Route '/': Landing page when unauthenticated, StudentDashboard when student
  if (studentToken && studentRole === 'student') {
    return (
      <StudentDashboard
        onNavigate={navigate}
        onStudentLogout={handleStudentLogout}
      />
    )
  }

  return (
    <UnifiedAuthLandingPage
      onNavigateToStudentLogin={handleNavigateToStudentLogin}
      onNavigateToStudentRegister={handleNavigateToRegister}
      onNavigateToStaffLogin={handleNavigateToStaffLogin}
      onNavigateToAdminLogin={handleNavigateToAdminLogin}
    />
  )
}

export default App
