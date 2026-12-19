import { useCallback, useEffect, useState } from 'react'
import { StaffDashboard } from './components/StaffDashboard'
import { StudentDashboard } from './components/StudentDashboard'
import './App.css'

type AppRoute = '/' | '/staff'

function getRouteFromLocation(): AppRoute {
  const normalized = window.location.pathname.replace(/\/+$/, '') || '/'
  return normalized === '/staff' ? '/staff' : '/'
}

function App() {
  const [route, setRoute] = useState<AppRoute>(getRouteFromLocation)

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

  if (route === '/staff') {
    return <StaffDashboard onNavigate={navigate} />
  }

  return <StudentDashboard onNavigate={navigate} />
}

export default App
