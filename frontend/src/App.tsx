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
  clearStaffFullName,
  clearStaffRole,
  clearStaffToken,
  clearStudentFullName,
  clearStudentId,
  clearStudentRole,
  clearStudentToken,
  getStoredStaffAssignedServiceIds,
  getStoredStaffFullName,
  getStoredStaffRole,
  getStoredStaffToken,
  getStoredStudentFullName,
  getStoredStudentId,
  getStoredStudentRole,
  getStoredStudentToken,
  storeStaffAssignedServiceIds,
  storeStaffFullName,
  storeStaffRole,
  storeStaffToken,
  storeStudentFullName,
  storeStudentId,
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
  const [staffToken, setStaffToken] = useState<string | null>(() => {
    const token = getStoredStaffToken()
    const role = getStoredStaffRole()
    if (token && !(role === 'staff' || role === 'admin')) {
      clearStaffToken()
      clearStaffRole()
      clearStaffAssignedServiceIds()
      clearStaffFullName()
      return null
    }
    return token
  })
  const [staffRole, setStaffRole] = useState<string | null>(() => {
    const role = getStoredStaffRole()
    if (role !== 'staff' && role !== 'admin') {
      clearStaffToken()
      clearStaffRole()
      clearStaffAssignedServiceIds()
      clearStaffFullName()
      return null
    }
    return role
  })
  const [staffAssignedServiceIds, setStaffAssignedServiceIds] = useState<
    number[]
  >(() => {
    const role = getStoredStaffRole()
    if (role !== 'staff' && role !== 'admin') {
      return []
    }
    return getStoredStaffAssignedServiceIds()
  })
  const [staffFullName, setStaffFullName] = useState<string | null>(() => {
    const role = getStoredStaffRole()
    if (role !== 'staff' && role !== 'admin') {
      return null
    }
    return getStoredStaffFullName()
  })
  const [studentToken, setStudentToken] = useState<string | null>(() =>
    getStoredStudentToken()
  )
  const [studentRole, setStudentRole] = useState<string | null>(() =>
    getStoredStudentRole()
  )
  const [studentFullName, setStudentFullName] = useState<string | null>(() =>
    getStoredStudentFullName()
  )
  const [studentId, setStudentId] = useState<number | null>(() =>
    getStoredStudentId()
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
    (token: string, role: string, assignedServiceIds: number[], fullName: string) => {
      if (role !== 'staff' && role !== 'admin') {
        return
      }
      storeStaffToken(token)
      storeStaffRole(role)
      storeStaffAssignedServiceIds(assignedServiceIds)
      storeStaffFullName(fullName)
      setStaffToken(token)
      setStaffRole(role)
      setStaffAssignedServiceIds(assignedServiceIds)
      setStaffFullName(fullName)
      navigate('/staff')
    },
    [navigate]
  )

  const handleStaffLogout = useCallback(() => {
    clearStaffToken()
    clearStaffRole()
    clearStaffAssignedServiceIds()
    clearStaffFullName()
    setStaffToken(null)
    setStaffRole(null)
    setStaffAssignedServiceIds([])
    setStaffFullName(null)
  }, [])

  const handleStudentLogin = useCallback(
    (token: string, role: string, fullName: string, userId: number) => {
      if (role !== 'student') {
        return
      }
      storeStudentToken(token)
      storeStudentRole(role)
      storeStudentFullName(fullName)
      storeStudentId(userId)
      setStudentToken(token)
      setStudentRole(role)
      setStudentFullName(fullName)
      setStudentId(userId)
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
    clearStudentFullName()
    clearStudentId()
    setStudentToken(null)
    setStudentRole(null)
    setStudentFullName(null)
    setStudentId(null)
  }, [])

  if (route === '/staff') {
    if (studentToken && studentRole === 'student') {
      navigate('/')
      return null
    }
    if (!staffToken || (staffRole !== 'staff' && staffRole !== 'admin')) {
      return <StaffLogin onLogin={handleStaffLogin} />
    }
    if (staffRole === 'admin') {
      return (
        <AdministratorDashboard
          onStaffLogout={handleStaffLogout}
          onNavigate={navigate}
          fullName={staffFullName ?? ''}
        />
      )
    }
    return (
      <StaffDashboard
        onStaffLogout={handleStaffLogout}
        onNavigate={navigate}
        assignedServiceIds={staffAssignedServiceIds}
        fullName={staffFullName ?? ''}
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
        fullName={studentFullName ?? ''}
        studentId={studentId}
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
