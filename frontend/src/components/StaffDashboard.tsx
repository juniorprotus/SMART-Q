import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  QUEUE_POLL_INTERVAL_MS,
  STAFF_ASSIGNMENT_REFRESH_INTERVAL_MS,
  callNextTicket,
  cancelTicket,
  completeTicket,
  fetchServices,
  fetchStaffProfile,
  fetchTickets,
} from '../api/queueApi'
import type { Service, StaffTicket } from '../types/queue'

interface StaffDashboardProps {
  onStaffLogout: () => void
  onNavigate: (
    path: '/' | '/staff' | '/login/student' | '/register' | '/login/staff'
  ) => void
  assignedServiceIds: number[]
  fullName: string
}

function isSameStaffTicket(
  left: StaffTicket | null,
  right: StaffTicket | null
): boolean {
  if (left === right) return true
  if (!left || !right) return false
  return (
    left.id === right.id &&
    left.ticket_number === right.ticket_number &&
    left.status === right.status &&
    left.queue_position === right.queue_position &&
    left.estimated_wait_minutes === right.estimated_wait_minutes
  )
}

function isSameStaffTicketList(
  left: StaffTicket[],
  right: StaffTicket[]
): boolean {
  if (left.length !== right.length) return false
  return left.every((item, index) => isSameStaffTicket(item, right[index]))
}

function formatCreatedTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value
  }
  return parsed.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function StaffDashboard({
  onStaffLogout,
  onNavigate,
  assignedServiceIds,
  fullName,
}: StaffDashboardProps) {
  const [services, setServices] = useState<Service[]>([])
  const [selectedServiceId, setSelectedServiceId] = useState<number | null>(null)
  const [servingTicket, setServingTicket] = useState<StaffTicket | null>(null)
  const [waitingTickets, setWaitingTickets] = useState<StaffTicket[]>([])

  const [isLoadingServices, setIsLoadingServices] = useState(true)
  const [isLoadingQueue, setIsLoadingQueue] = useState(false)
  const [activeAction, setActiveAction] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  const queueRequestSeq = useRef(0)
  const isFetchingQueueRef = useRef(false)
  const activeActionRef = useRef<string | null>(null)
  const selectedServiceIdRef = useRef<number | null>(null)
  const lastErrorWasPollRef = useRef(false)
  const isRefreshingProfileRef = useRef(false)
  const isMountedRef = useRef(false)

  const handleAuthError = useCallback((err: unknown): boolean => {
    if (err instanceof ApiError && err.status === 401) {
      onStaffLogout()
      return true
    }
    return false
  }, [onStaffLogout])

  useEffect(() => {
    activeActionRef.current = activeAction
  }, [activeAction])

  useEffect(() => {
    selectedServiceIdRef.current = selectedServiceId
  }, [selectedServiceId])

  const loadQueues = useCallback(async (serviceId: number) => {
    const requestId = ++queueRequestSeq.current
    isFetchingQueueRef.current = true

    try {
      const [servingList, waitingList] = await Promise.all([
        fetchTickets(serviceId, 'serving'),
        fetchTickets(serviceId, 'waiting'),
      ])

      if (
        requestId !== queueRequestSeq.current ||
        selectedServiceIdRef.current !== serviceId
      ) {
        return
      }

      const nextServing = servingList[0] ?? null
      setServingTicket((prev) =>
        isSameStaffTicket(prev, nextServing) ? prev : nextServing
      )
      setWaitingTickets((prev) =>
        isSameStaffTicketList(prev, waitingList) ? prev : waitingList
      )

      if (lastErrorWasPollRef.current) {
        lastErrorWasPollRef.current = false
        setError(null)
      }
    } catch (err) {
      if (handleAuthError(err)) return
      if (
        requestId !== queueRequestSeq.current ||
        selectedServiceIdRef.current !== serviceId
      ) {
        return
      }
      lastErrorWasPollRef.current = false
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load queue data for this service.'
      )
    } finally {
      isFetchingQueueRef.current = false
      if (
        requestId === queueRequestSeq.current &&
        selectedServiceIdRef.current === serviceId
      ) {
        setIsLoadingQueue(false)
      }
    }
  }, [handleAuthError])

  // Refresh assigned services from the live staff profile, separate from
  // the five-second queue poll. Prevents overlapping refresh requests.
  const refreshAssignments = useCallback(async () => {
    if (isRefreshingProfileRef.current) return
    isRefreshingProfileRef.current = true

    try {
      const [profile, data] = await Promise.all([
        fetchStaffProfile(),
        fetchServices(),
      ])

      if (!isMountedRef.current) return

      const assignedIds = profile.assigned_service_ids
      const availableServices = assignedIds.length > 0
        ? data.filter((s) => assignedIds.includes(s.id))
        : []

      setServices(availableServices)

      // Clear an invalid selected service (removed or deactivated).
      if (
        selectedServiceIdRef.current !== null &&
        !availableServices.some((s) => s.id === selectedServiceIdRef.current)
      ) {
        setSelectedServiceId(null)
        setServingTicket(null)
        setWaitingTickets([])
      }
    } catch (err) {
      if (handleAuthError(err)) return
      // Temporary network failure: keep existing dashboard state.
    } finally {
      isRefreshingProfileRef.current = false
    }
  }, [handleAuthError])

  // Load active services and the staff profile on mount. Refresh assignments
  // periodically and when the dashboard becomes visible again.
  useEffect(() => {
    isMountedRef.current = true

    let ignore = false

    async function initServices() {
      try {
        // Load current active services.
        const data = await fetchServices()
        if (ignore) return

        // Load the live assigned service IDs from the staff profile, falling
        // back to the login-time snapshot if the profile request fails.
        let assignedIds: number[]
        try {
          const profile = await fetchStaffProfile()
          assignedIds = profile.assigned_service_ids
        } catch (profileErr) {
          if (handleAuthError(profileErr)) return
          assignedIds = assignedServiceIds
        }
        if (ignore) return

        const availableServices = assignedIds.length > 0
          ? data.filter((s) => assignedIds.includes(s.id))
          : []

        if (ignore) return

        setServices(availableServices)

        if (availableServices.length > 0) {
          setIsLoadingQueue(true)
          setSelectedServiceId(availableServices[0].id)
        } else {
          setSelectedServiceId(null)
        }
      } catch (err) {
        if (ignore) return
        lastErrorWasPollRef.current = false
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load university services.'
        )
      } finally {
        if (!ignore) {
          setIsLoadingServices(false)
        }
      }
    }

    initServices()

    // Periodic assignment refresh (~30s), separate from the 5s queue poll.
    const refreshInterval = window.setInterval(() => {
      void refreshAssignments()
    }, STAFF_ASSIGNMENT_REFRESH_INTERVAL_MS)

    // Refresh assignments when the dashboard becomes visible again.
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        void refreshAssignments()
      }
    }
    window.addEventListener('visibilitychange', handleVisibilityChange)
    window.addEventListener('focus', handleVisibilityChange)

    return () => {
      ignore = true
      isMountedRef.current = false
      window.clearInterval(refreshInterval)
      window.removeEventListener('visibilitychange', handleVisibilityChange)
      window.removeEventListener('focus', handleVisibilityChange)
    }
  }, [refreshAssignments, handleAuthError, assignedServiceIds])

  // Fetch and poll serving + waiting queues every 5s for selectedServiceId
  useEffect(() => {
    if (selectedServiceId === null) {
      return
    }

    let ignore = false
    const serviceId = selectedServiceId

    async function syncQueues(isBackgroundPoll: boolean) {
      if (ignore) return
      if (isBackgroundPoll) {
        if (isFetchingQueueRef.current || activeActionRef.current !== null) {
          return
        }
      }

      const requestId = ++queueRequestSeq.current
      isFetchingQueueRef.current = true

      try {
        const [servingList, waitingList] = await Promise.all([
          fetchTickets(serviceId, 'serving'),
          fetchTickets(serviceId, 'waiting'),
        ])

        if (ignore || requestId !== queueRequestSeq.current) return

        const nextServing = servingList[0] ?? null
        setServingTicket((prev) =>
          isSameStaffTicket(prev, nextServing) ? prev : nextServing
        )
        setWaitingTickets((prev) =>
          isSameStaffTicketList(prev, waitingList) ? prev : waitingList
        )

        if (lastErrorWasPollRef.current) {
          lastErrorWasPollRef.current = false
          setError(null)
        }
      } catch (err) {
        if (handleAuthError(err)) return
        if (ignore || requestId !== queueRequestSeq.current) return
        lastErrorWasPollRef.current = isBackgroundPoll
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load queue data for this service.'
        )
      } finally {
        isFetchingQueueRef.current = false
        if (
          !ignore &&
          !isBackgroundPoll &&
          requestId === queueRequestSeq.current
        ) {
          setIsLoadingQueue(false)
        }
      }
    }

    void syncQueues(false)
    const intervalId = window.setInterval(() => {
      void syncQueues(true)
    }, QUEUE_POLL_INTERVAL_MS)

    return () => {
      ignore = true
      queueRequestSeq.current += 1
      window.clearInterval(intervalId)
    }
  }, [selectedServiceId, handleAuthError])

  const selectedService = services.find(
    (service) => service.id === selectedServiceId
  )
  const isBusy = activeAction !== null

  function handleSelectService(serviceId: number) {
    if (isBusy || serviceId === selectedServiceId) return
    queueRequestSeq.current += 1
    isFetchingQueueRef.current = false
    lastErrorWasPollRef.current = false
    setIsLoadingQueue(true)
    setSelectedServiceId(serviceId)
    setError(null)
    setStatusMessage(null)
  }

  async function handleRefresh() {
    if (selectedServiceId === null || isBusy) return

    activeActionRef.current = 'refresh'
    setActiveAction('refresh')
    setIsLoadingQueue(true)
    lastErrorWasPollRef.current = false
    setError(null)
    setStatusMessage(null)

    try {
      await loadQueues(selectedServiceId)
    } finally {
      activeActionRef.current = null
      setActiveAction(null)
    }
  }

  async function handleCallNext() {
    if (
      selectedServiceId === null ||
      isBusy ||
      servingTicket !== null ||
      waitingTickets.length === 0
    ) {
      return
    }

    queueRequestSeq.current += 1
    activeActionRef.current = 'call-next'
    setActiveAction('call-next')
    lastErrorWasPollRef.current = false
    setError(null)
    setStatusMessage(null)

    try {
      const called = await callNextTicket(selectedServiceId)
      await loadQueues(selectedServiceId)
      setStatusMessage(`Now serving ${called.ticket_number}.`)
    } catch (err) {
      if (handleAuthError(err)) return
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to call the next waiting student.'
      )
      await loadQueues(selectedServiceId)
    } finally {
      activeActionRef.current = null
      setActiveAction(null)
    }
  }

  async function handleCompleteServing() {
    if (!servingTicket || selectedServiceId === null || isBusy) return

    queueRequestSeq.current += 1
    activeActionRef.current = 'complete'
    setActiveAction('complete')
    lastErrorWasPollRef.current = false
    setError(null)
    setStatusMessage(null)

    try {
      const completed = await completeTicket(servingTicket.ticket_number)
      await loadQueues(selectedServiceId)
      setStatusMessage(`Marked ${completed.ticket_number} as completed.`)
    } catch (err) {
      if (handleAuthError(err)) return
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to complete the current ticket.'
      )
      await loadQueues(selectedServiceId)
    } finally {
      activeActionRef.current = null
      setActiveAction(null)
    }
  }

  async function handleCancelWaiting(ticketNumber: string) {
    if (selectedServiceId === null || isBusy) return

    const actionKey = `cancel:${ticketNumber}`
    queueRequestSeq.current += 1
    activeActionRef.current = actionKey
    setActiveAction(actionKey)
    lastErrorWasPollRef.current = false
    setError(null)
    setStatusMessage(null)

    try {
      const cancelled = await cancelTicket(ticketNumber)
      await loadQueues(selectedServiceId)
      setStatusMessage(`Cancelled waiting ticket ${cancelled.ticket_number}.`)
    } catch (err) {
      if (handleAuthError(err)) return
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to cancel the waiting ticket.'
      )
      await loadQueues(selectedServiceId)
    } finally {
      activeActionRef.current = null
      setActiveAction(null)
    }
  }

  const callNextDisabled =
    !selectedService ||
    isBusy ||
    isLoadingServices ||
    isLoadingQueue ||
    servingTicket !== null ||
    waitingTickets.length === 0

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">S</div>
          <div>
            <h2>SMART-Q</h2>
            <span>STAFF QUEUE CONSOLE</span>
          </div>
        </div>

        <div className="nav-label">STAFF MENU</div>

        <nav className="navigation">
          <a className="nav-item active" href="#staff-overview">
            <span>▦</span> Queue Desk
          </a>
          <a className="nav-item" href="#serving-section">
            <span>◈</span> Now Serving
          </a>
          <a className="nav-item" href="#waiting-queue">
            <span>▤</span> Waiting Queue
          </a>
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
            <strong>FIFO Queue Policy</strong>
            <p>
              Students are called strictly in arrival order, one active ticket
              per service desk.
            </p>
          </div>

          <p className="sidebar-footer">SMART-Q Staff Console · 2026</p>
        </div>
      </aside>

      <main className="main-content" id="staff-overview">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Staff portal / Queue Management</span>
            <h1>Staff Dashboard</h1>
          </div>

          <div className="staff-topbar-actions">
            <button
              type="button"
              className="secondary-button"
              onClick={handleRefresh}
              disabled={selectedServiceId === null || isBusy || isLoadingQueue}
            >
              {activeAction === 'refresh' || isLoadingQueue
                ? 'Refreshing...'
                : '↻ Refresh Queue'}
            </button>

            <button
              type="button"
              className="secondary-button"
              onClick={onStaffLogout}
            >
              Sign out
            </button>

            <div className="profile">
              <div className="avatar staff-avatar">STF</div>
              <div>
                <strong>Staff</strong>
                <span>Welcome, {fullName}</span>
              </div>
            </div>
          </div>
        </header>

        <section className="staff-service-bar" aria-label="Select service desk">
          <div className="section-heading">
            <div>
              <span className="eyebrow">SERVICE DESK</span>
              <h2>Select a service queue</h2>
              <p>
                Switch between university services to manage the active desk and
                waiting queue.
              </p>
            </div>
            <span className="demo-label">FIFO ENFORCED</span>
          </div>

          {isLoadingServices && <p>Loading available services...</p>}

          {!isLoadingServices && services.length === 0 && !error && (
            <p className="empty-state-text">
              No service has been assigned to your account. Please contact your
              administrator.
            </p>
          )}

          <div className="staff-service-tabs">
            {services.map((service) => (
              <button
                key={service.id}
                type="button"
                disabled={isBusy}
                aria-pressed={selectedServiceId === service.id}
                className={`staff-service-tab ${
                  selectedServiceId === service.id ? 'selected' : ''
                }`}
                onClick={() => handleSelectService(service.id)}
              >
                <strong>{service.name}</strong>
                <span>{service.average_service_minutes} min avg</span>
              </button>
            ))}
          </div>
        </section>

        <section className="stats-grid" aria-label="Service queue metrics">
          <div className="stat-card">
            <span className="stat-label">Currently serving</span>
            <strong>{servingTicket ? servingTicket.ticket_number : 'None'}</strong>
            <span className="stat-note">
              {servingTicket ? (
                <>
                  <span className="status-dot"></span> Active at desk
                </>
              ) : (
                'Desk ready for next student'
              )}
            </span>
          </div>

          <div className="stat-card">
            <span className="stat-label">Waiting in queue</span>
            <strong>{String(waitingTickets.length).padStart(2, '0')}</strong>
            <span className="stat-note">
              {selectedService ? selectedService.name : 'No service selected'}
            </span>
          </div>

          <div className="stat-card">
            <span className="stat-label">Average service time</span>
            <strong>
              {selectedService
                ? `${selectedService.average_service_minutes} min`
                : '--'}
            </strong>
            <span className="stat-note">Per student estimate</span>
          </div>
        </section>

        {error && (
          <div role="alert" className="error-message">
            {error}
          </div>
        )}

        {statusMessage && !error && (
          <div role="status" className="success-message">
            {statusMessage}
          </div>
        )}

        <section className="staff-workspace">
          <div className="staff-card serving-card" id="serving-section">
            <div className="staff-card-header">
              <div>
                <span className="eyebrow">ACTIVE DESK</span>
                <h2>Currently serving</h2>
              </div>

              <button
                type="button"
                className="join-button"
                onClick={handleCallNext}
                disabled={callNextDisabled}
              >
                {activeAction === 'call-next'
                  ? 'Calling next...'
                  : 'Call Next Student →'}
              </button>
            </div>

            {isLoadingQueue && !servingTicket && waitingTickets.length === 0 ? (
              <p className="empty-state-text">Loading current desk status...</p>
            ) : servingTicket ? (
              <div className="serving-ticket-box">
                <div className="serving-ticket-main">
                  <span className="status-badge status-serving">
                    {servingTicket.status}
                  </span>
                  <strong className="serving-ticket-number">
                    {servingTicket.ticket_number}
                  </strong>
                  <p className="serving-ticket-meta">
                    {servingTicket.service_name} · Issued at{' '}
                    {formatCreatedTime(servingTicket.created_at)}
                  </p>
                </div>

                <button
                  type="button"
                  className="complete-button"
                  onClick={handleCompleteServing}
                  disabled={isBusy}
                >
                  {activeAction === 'complete'
                    ? 'Completing...'
                    : '✓ Mark Completed'}
                </button>
              </div>
            ) : (
              <div className="empty-queue-box">
                <strong>No student is currently being served</strong>
                <p>
                  {waitingTickets.length > 0
                    ? `Click "Call Next Student" to serve ${waitingTickets[0].ticket_number}.`
                    : 'Waiting queue is currently empty.'}
                </p>
              </div>
            )}
          </div>

          <div className="staff-card waiting-card" id="waiting-queue">
            <div className="staff-card-header">
              <div>
                <span className="eyebrow">FIFO QUEUE</span>
                <h2>Waiting queue</h2>
              </div>
              <span className="demo-label">
                {waitingTickets.length}{' '}
                {waitingTickets.length === 1 ? 'STUDENT' : 'STUDENTS'}
              </span>
            </div>

            {isLoadingQueue && waitingTickets.length === 0 ? (
              <p className="empty-state-text">Loading waiting queue...</p>
            ) : waitingTickets.length === 0 ? (
              <div className="empty-queue-box">
                <strong>No waiting tickets</strong>
                <p>
                  New student tickets for{' '}
                  {selectedService?.name ?? 'this service'} will appear here in
                  FIFO order.
                </p>
              </div>
            ) : (
              <div className="waiting-list" role="list">
                {waitingTickets.map((item) => {
                  const isCancellingThis =
                    activeAction === `cancel:${item.ticket_number}`

                  return (
                    <div
                      key={item.id}
                      role="listitem"
                      className="waiting-row"
                    >
                      <div className="waiting-row-left">
                        <span className="position-pill">
                          #{item.queue_position}
                        </span>
                        <div>
                          <strong className="waiting-ticket-number">
                            {item.ticket_number}
                          </strong>
                          <span className="waiting-ticket-meta">
                            Est. wait: {item.estimated_wait_minutes} min ·
                            Joined {formatCreatedTime(item.created_at)}
                          </span>
                        </div>
                      </div>

                      <div className="waiting-row-actions">
                        <span className="status-badge status-waiting">
                          {item.status}
                        </span>
                        <button
                          type="button"
                          className="cancel-button"
                          onClick={() => handleCancelWaiting(item.ticket_number)}
                          disabled={isBusy}
                        >
                          {isCancellingThis ? 'Cancelling...' : 'Cancel'}
                        </button>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </section>

        <footer className="main-footer">
          <span>© 2026 SMART-Q · Staff Queue Management</span>
          <span>Strict FIFO processing enabled.</span>
        </footer>
      </main>
    </div>
  )
}
