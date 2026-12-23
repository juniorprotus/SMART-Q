import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  QUEUE_POLL_INTERVAL_MS,
  createTicket,
  fetchMyTickets,
  fetchServices,
  fetchTicket,
  storeActiveTicket,
} from '../api/queueApi'
import type { Service, Ticket } from '../types/queue'

interface StudentDashboardProps {
  onNavigate: (
    path: '/' | '/staff' | '/login/student' | '/register' | '/login/staff'
  ) => void
  onStudentLogout: () => void
  fullName: string
  studentId: number | null
}

const TICKET_STATUS_LABELS: Record<string, string> = {
  waiting: 'Waiting',
  serving: 'Now Serving',
  completed: 'Completed',
  cancelled: 'Cancelled',
}

function getTicketStatusLabel(status: string): string {
  return TICKET_STATUS_LABELS[status] ?? status
}

function isTerminalTicketStatus(status: string): boolean {
  return status === 'completed' || status === 'cancelled'
}

export function StudentDashboard({
  onNavigate,
  onStudentLogout,
  fullName,
  studentId,
}: StudentDashboardProps) {
  const [services, setServices] = useState<Service[]>([])
  const [selectedServiceId, setSelectedServiceId] = useState<number | null>(
    null
  )
  const [tickets, setTickets] = useState<Ticket[]>([])

  const [isLoading, setIsLoading] = useState(true)
  const [isRecoveringTickets, setIsRecoveringTickets] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const activeTicketsRef = useRef<Ticket[]>([])
  const isPollingTicketsRef = useRef(false)
  const isRefreshingServicesRef = useRef(false)
  const isSubmittingRef = useRef(false)
  const lastErrorWasPollRef = useRef(false)

  const handleAuthError = useCallback((err: unknown): boolean => {
    if (err instanceof ApiError && err.status === 401) {
      onStudentLogout()
      return true
    }
    return false
  }, [onStudentLogout])

  const activeTickets = tickets.filter(
    (t) => !isTerminalTicketStatus(t.status)
  )
  const terminalTickets = tickets.filter((t) => isTerminalTicketStatus(t.status))

  const hasActiveTicketForService = useCallback(
    (serviceId: number): boolean => {
      const service = services.find((s) => s.id === serviceId)
      if (!service) return false
      return activeTickets.some((t) => t.service_name === service.name)
    },
    [services, activeTickets]
  )

  // Load services and recover all active tickets from the server on mount.
  // Server-side recovery via GET /api/tickets/my works without localStorage
  // and on any browser or device.
  useEffect(() => {
    let ignore = false

    async function initDashboard() {
      setIsRecoveringTickets(true)

      try {
        const [servicesResult, ticketsResult] = await Promise.allSettled([
          fetchServices(),
          fetchMyTickets(),
        ])

        if (ignore) return

        let recoveredTickets: Ticket[] = []
        let recoveryError: string | null = null

        if (ticketsResult.status === 'fulfilled') {
          recoveredTickets = ticketsResult.value
          setTickets(recoveredTickets)

          // Keep localStorage in sync for convenience, but recovery is
          // server-side and does not depend on it.
          if (studentId !== null) {
            const activeNow = recoveredTickets.filter(
              (t) => !isTerminalTicketStatus(t.status)
            )
            if (activeNow.length > 0) {
              try {
                window.localStorage.setItem(
                  `smartq_active_ticket_${studentId}`,
                  activeNow[0].ticket_number
                )
              } catch {
                // Ignore storage quota or restricted context errors
              }
            } else {
              try {
                window.localStorage.removeItem(
                  `smartq_active_ticket_${studentId}`
                )
              } catch {
                // Ignore storage errors
              }
            }
          }
        } else {
          const reason = ticketsResult.reason
          if (handleAuthError(reason)) return
          if (reason instanceof ApiError && reason.status === 403) {
            recoveryError =
              'Your tickets cannot be accessed by your account. You can generate a new ticket below.'
          } else if (reason instanceof ApiError && reason.status === 404) {
            recoveryError =
              'No tickets were found for your account. You can generate a new ticket below.'
          } else {
            recoveryError =
              reason instanceof Error
                ? `${reason.message} Please refresh to retry recovery.`
                : 'Unable to recover your tickets right now.'
          }
        }

        if (servicesResult.status === 'fulfilled') {
          const loadedServices = servicesResult.value
          setServices(loadedServices)

          if (loadedServices.length > 0) {
            // Prefer a service with no active ticket, otherwise the first.
            const availableService = loadedServices.find(
              (s) => !hasActiveTicketForService(s.id)
            )
            setSelectedServiceId(
              availableService ? availableService.id : loadedServices[0].id
            )
          }

          if (recoveryError) {
            lastErrorWasPollRef.current = false
            setError(recoveryError)
          }
        } else {
          const reason = servicesResult.reason
          if (handleAuthError(reason)) return
          lastErrorWasPollRef.current = false
          setError(
            reason instanceof Error
              ? reason.message
              : 'Something went wrong while loading services.'
          )
        }
      } finally {
        if (!ignore) {
          setIsLoading(false)
          setIsRecoveringTickets(false)
        }
      }
    }

    initDashboard()
    return () => {
      ignore = true
    }
  }, [handleAuthError, studentId])

  // Refresh available services periodically and on visibility/focus changes
  // so deactivated services disappear and newly activated ones appear without
  // requiring a manual page reload.
  useEffect(() => {
    async function refreshServices() {
      if (isRefreshingServicesRef.current) return
      isRefreshingServicesRef.current = true
      try {
        const loadedServices = await fetchServices()
        setServices(loadedServices)

        const stillValid =
          selectedServiceId !== null &&
          loadedServices.some((s) => s.id === selectedServiceId && s.is_active)

        if (!stillValid && loadedServices.length > 0) {
          const availableService = loadedServices.find(
            (s) => !activeTickets.some((t) => t.service_name === s.name)
          )
          setSelectedServiceId(
            availableService ? availableService.id : loadedServices[0].id
          )
        } else if (loadedServices.length === 0) {
          setSelectedServiceId(null)
        }
      } catch (err) {
        if (handleAuthError(err)) return
        // Keep existing services on transient errors.
      } finally {
        isRefreshingServicesRef.current = false
      }
    }

    const intervalId = window.setInterval(() => {
      void refreshServices()
    }, QUEUE_POLL_INTERVAL_MS)

    function handleVisibilityChange() {
      if (document.visibilityState === 'visible') {
        void refreshServices()
      }
    }

    function handleFocus() {
      void refreshServices()
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)
    window.addEventListener('focus', handleFocus)

    return () => {
      window.clearInterval(intervalId)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      window.removeEventListener('focus', handleFocus)
    }
  }, [handleAuthError, selectedServiceId, activeTickets])

  // Poll all active tickets every 5 seconds until they reach a terminal state.
  useEffect(() => {
    if (activeTickets.length === 0 || isPollingTicketsRef.current) {
      return
    }

    activeTicketsRef.current = activeTickets

    async function pollTickets() {
      if (isPollingTicketsRef.current) {
        return
      }
      isPollingTicketsRef.current = true

      const activeNow = activeTicketsRef.current

      await Promise.all(
        activeNow.map(async (ticket) => {
          try {
            const latest = await fetchTicket(ticket.ticket_number)

            if (isTerminalTicketStatus(latest.status)) {
              if (studentId !== null) {
                try {
                  window.localStorage.removeItem(
                    `smartq_active_ticket_${studentId}`
                  )
                } catch {
                  // Ignore storage errors
                }
              }
            }

            setTickets((prev) => {
              const exists = prev.some(
                (t) => t.ticket_number === latest.ticket_number
              )
              if (!exists) return prev
              return prev.map((t) =>
                t.ticket_number === latest.ticket_number ? latest : t
              )
            })

            if (lastErrorWasPollRef.current) {
              lastErrorWasPollRef.current = false
              setError(null)
            }
          } catch (err) {
            if (handleAuthError(err)) return
            if (err instanceof ApiError && err.status === 403) {
              setTickets((prev) =>
                prev.filter((t) => t.ticket_number !== ticket.ticket_number)
              )
              lastErrorWasPollRef.current = false
              setError(
                'This ticket cannot be accessed by your account. You can generate a new ticket below.'
              )
              return
            }
            if (err instanceof ApiError && err.status === 404) {
              setTickets((prev) =>
                prev.filter((t) => t.ticket_number !== ticket.ticket_number)
              )
              lastErrorWasPollRef.current = false
              setError(
                'Your ticket is no longer available. You can generate a new ticket below.'
              )
              return
            }
            lastErrorWasPollRef.current = true
            setError(
              err instanceof Error
                ? `${err.message} Showing your last known ticket details.`
                : 'Unable to refresh ticket status. Showing your last known ticket details.'
            )
          } finally {
            isPollingTicketsRef.current = false
          }
        })
      )
    }

    void pollTickets()

    const intervalId = window.setInterval(() => {
      void pollTickets()
    }, QUEUE_POLL_INTERVAL_MS)

    return () => {
      window.clearInterval(intervalId)
    }
  }, [activeTickets.length, handleAuthError, studentId])

  const selectedService = services.find(
    (service) => service.id === selectedServiceId
  )
  const hasActiveTicketForSelectedService = hasActiveTicketForService(
    selectedServiceId ?? -1
  )
  const totalActiveTickets = activeTickets.length

  function handleSelectService(serviceId: number) {
    setSelectedServiceId(serviceId)
    setError(null)
  }

  // Create a ticket through the backend. Blocked only when the student already
  // has an active (waiting/serving) ticket for the selected service.
  async function joinQueue() {
    if (
      !selectedService ||
      hasActiveTicketForSelectedService ||
      isSubmittingRef.current ||
      isSubmitting ||
      isRecoveringTickets
    ) {
      return
    }

    try {
      isSubmittingRef.current = true
      setIsSubmitting(true)
      lastErrorWasPollRef.current = false
      setError(null)

      const data = await createTicket(selectedService.id)
      if (!isTerminalTicketStatus(data.status) && studentId !== null) {
        try {
          storeActiveTicket(data.ticket_number, studentId)
        } catch {
          // Ignore storage errors
        }
      }
      setTickets((prev) => [...prev, data])
    } catch (err) {
      if (handleAuthError(err)) return
      lastErrorWasPollRef.current = false
      setError(
        err instanceof Error
          ? err.message
          : 'Something went wrong while creating your ticket.'
      )
    } finally {
      isSubmittingRef.current = false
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
            <span>SMARTER QUEUES. BETTER SERVICE.</span>
          </div>
        </div>

        <div className="nav-label">MENU</div>

        <nav className="navigation">
          <a className="nav-item active" href="#dashboard">
            <span>▦</span> Dashboard
          </a>
          <a className="nav-item" href="#services">
            <span>▤</span> Available services
          </a>
          <a className="nav-item" href="#my-ticket">
            <span>▣</span> My queue tickets
          </a>
        </nav>

        <div className="nav-label nav-label-portal">PORTALS</div>

        <nav className="navigation">
          <a
            className="nav-item"
            href="/staff"
            onClick={(event) => {
              event.preventDefault()
              onNavigate('/staff')
            }}
          >
            <span>◈</span> Staff Dashboard
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="help-card">
            <strong>Need assistance?</strong>
            <p>Get help with using the SMART-Q platform.</p>
            <a href="mailto:support@smartq.example">
              Contact support →
            </a>
          </div>

          <p className="sidebar-footer">SMART-Q Prototype · 2026</p>
        </div>
      </aside>

      <main className="main-content" id="dashboard">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Student portal / Dashboard</span>
            <h1>Student Dashboard</h1>
          </div>

          <div className="profile">
            <div className="avatar">ST</div>
            <div>
              <strong>Student</strong>
              <span>Welcome, {fullName}</span>
            </div>
            <button
              type="button"
              className="secondary-button"
              onClick={onStudentLogout}
            >
              Sign out
            </button>
          </div>
        </header>

        <section className="welcome-banner">
          <div className="welcome-copy">
            <span className="eyebrow">UNIVERSITY SERVICE MANAGEMENT</span>

            <h2>
              Skip the physical queue.
              <br />
              Manage your time better.
            </h2>

            <p>
              Choose a university service, join its virtual queue and track
              your position without waiting in a physical line.
            </p>

            <a href="#services" className="primary-link">
              Explore services <span>→</span>
            </a>
          </div>

          <div className="banner-graphic" aria-hidden="true">
            <div className="graphic-circle">
              <div className="graphic-card">
                <span className="graphic-dot"></span>
                <span className="graphic-line"></span>
                <span className="graphic-line short"></span>
                <div className="graphic-number">Q</div>
              </div>
            </div>
          </div>
        </section>

        <section className="services-section" id="services">
          <div className="section-heading">
            <div>
              <span className="eyebrow">GET STARTED</span>
              <h2>Choose a service</h2>
              <p>Select the office you would like to visit.</p>
            </div>

            <span className="demo-label">BACKEND CONNECTED</span>
          </div>

          {isLoading && <p>Loading available services...</p>}

          {!isLoading && services.length === 0 && !error && (
            <p>No services are currently available.</p>
          )}

          <div className="service-grid">
            {services.map((service, index) => (
              <button
                type="button"
                key={service.id}
                disabled={
                  !service.is_active ||
                  isLoading ||
                  isRecoveringTickets ||
                  hasActiveTicketForService(service.id)
                }
                className={`service-card ${
                  selectedServiceId === service.id ? 'selected' : ''
                } ${hasActiveTicketForService(service.id)
                  ? 'has-active-ticket'
                  : ''}`}
                onClick={() => handleSelectService(service.id)}
              >
                <div className="service-card-top">
                  <span className="service-icon">
                    {String(index + 1).padStart(2, '0')}
                  </span>

                  <span className="service-arrow">↗</span>
                </div>

                <h3>{service.name}</h3>
                <p>{service.description}</p>

                <div className="service-meta">
                  <span>
                    {service.average_service_minutes} min average service
                  </span>
                  <span>
                    {service.is_active ? 'Available' : 'Unavailable'}
                  </span>
                </div>

                {hasActiveTicketForService(service.id) && (
                  <span className="service-active-badge">Active ticket</span>
                )}
              </button>
            ))}
          </div>
        </section>

        <section className="queue-panel" id="my-ticket">
          <div className="queue-info">
            <span className="eyebrow">QUEUE REQUEST</span>

            {activeTickets.length > 0 ? (
              <>
                <h2>Your active tickets</h2>
                <p>
                  You have {activeTickets.length} active ticket{
                    activeTickets.length === 1 ? '' : 's'
                  } across your selected services.
                </p>
              </>
            ) : (
              <>
                <h2>Ready to join a queue?</h2>
                <p>
                  Select a service to create a virtual ticket and track your
                  place in line.
                </p>
              </>
            )}
          </div>

          {selectedService && (
            <div className="queue-action">
              <div className="wait-estimate">
                <span>
                  {hasActiveTicketForSelectedService
                    ? `Active wait (${selectedService.name})`
                    : 'Estimated waiting time'}
                </span>
                <strong>
                  {selectedService
                    ? `${selectedService.average_service_minutes} min average service`
                    : '--'}
                </strong>
              </div>

              <button
                type="button"
                className="join-button"
                onClick={joinQueue}
                disabled={
                  !selectedService ||
                  !selectedService.is_active ||
                  hasActiveTicketForSelectedService ||
                  isSubmitting ||
                  isRecoveringTickets
                }
              >
                {isRecoveringTickets
                  ? 'Restoring tickets...'
                  : isSubmitting
                    ? 'Creating ticket...'
                    : hasActiveTicketForSelectedService
                      ? 'Active ticket for this service'
                      : 'Join virtual queue'}
                <span>→</span>
              </button>
            </div>
          )}

          <div className="stats-grid" aria-label="Queue overview">
            <div className="stat-card">
              <span className="stat-label">Available services</span>
              <strong>{String(services.length).padStart(2, '0')}</strong>
              <span className="stat-note">Loaded from backend</span>
            </div>

            <div className="stat-card">
              <span className="stat-label">Services operating</span>
              <strong>
                {String(services.filter((service) => service.is_active).length).padStart(2, '0')}
              </strong>
              <span className="stat-note">
                <span className="status-dot"></span> Active services
              </span>
            </div>

            <div className="stat-card">
              <span className="stat-label">Your active tickets</span>
              <strong>{String(totalActiveTickets).padStart(2, '0')}</strong>
              <span className="stat-note">
                {totalActiveTickets > 0
                  ? activeTickets.map((t) => t.service_name).join(', ')
                  : 'No active tickets'}
              </span>
            </div>
          </div>

          {activeTickets.length > 0 && (
            <div className="active-tickets-list" role="status">
              {activeTickets.map((ticket) => {
                const serviceForTicket = services.find(
                  (s) => s.name === ticket.service_name
                )
                const isSelectedService =
                  serviceForTicket?.id === selectedServiceId
                return (
                  <div
                    key={ticket.ticket_number}
                    className={`ticket-card ${isSelectedService ? 'selected-service' : ''}`}
                  >
                    <div className="ticket-number">
                      {ticket.ticket_number}
                    </div>
                    <span
                      className={`status-badge status-${ticket.status}`}
                    >
                      {getTicketStatusLabel(ticket.status)}
                    </span>
                    <div className="ticket-info">
                      <div className="ticket-info-row">
                        <span className="ticket-info-label">Service</span>
                        <span className="ticket-info-value">
                          {ticket.service_name}
                        </span>
                      </div>
                      <div className="ticket-info-row">
                        <span className="ticket-info-label">Position</span>
                        <span className="ticket-info-value">
                          {ticket.queue_position}
                        </span>
                      </div>
                      <div className="ticket-info-row">
                        <span className="ticket-info-label">Est. wait</span>
                        <span className="ticket-info-value">
                          {ticket.estimated_wait_minutes} min
                        </span>
                      </div>
                    </div>
                    {!isSelectedService && serviceForTicket && (
                      <button
                        type="button"
                        className="return-ticket-button"
                        onClick={() => handleSelectService(serviceForTicket.id)}
                      >
                        View {ticket.service_name} →
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          )}

          {terminalTickets.length > 0 && (
            <div className="ticket-history">
              <h3>Recent tickets</h3>
              <div className="ticket-history-list">
                {terminalTickets.map((ticket) => (
                  <div
                    key={ticket.ticket_number}
                    className={`ticket-card terminal status-${ticket.status}`}
                  >
                    <div className="ticket-number">
                      {ticket.ticket_number}
                    </div>
                    <span
                      className={`status-badge status-${ticket.status}`}
                    >
                      {getTicketStatusLabel(ticket.status)}
                    </span>
                    <div className="ticket-info">
                      <div className="ticket-info-row">
                        <span className="ticket-info-label">Service</span>
                        <span className="ticket-info-value">
                          {ticket.service_name}
                        </span>
                      </div>
                      <div className="ticket-info-row">
                        <span className="ticket-info-label">Final status</span>
                        <span className="ticket-info-value">
                          {getTicketStatusLabel(ticket.status)}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!selectedService && services.length > 0 && (
            <p className="empty-state">
              Please select a service to join its queue.
            </p>
          )}
        </section>

        {error && (
          <div role="alert" className="error-message">{error}</div>
        )}

        <footer className="main-footer">
          <span>© 2026 SMART-Q · University Queue Management Concept</span>
          <span>Built to make university services more accessible.</span>
        </footer>
      </main>
    </div>
  )
}
