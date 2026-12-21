import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  QUEUE_POLL_INTERVAL_MS,
  clearActiveTicket,
  createTicket,
  fetchServices,
  fetchTicket,
  getStoredActiveTicket,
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

function isSameTicketState(left: Ticket | null, right: Ticket): boolean {
  if (!left) return false
  return (
    left.ticket_number === right.ticket_number &&
    left.status === right.status &&
    left.queue_position === right.queue_position &&
    left.estimated_wait_minutes === right.estimated_wait_minutes
  )
}

export function StudentDashboard({
  onNavigate,
  onStudentLogout,
  fullName,
  studentId,
}: StudentDashboardProps) {
  const [services, setServices] = useState<Service[]>([])
  const [selectedServiceId, setSelectedServiceId] = useState<number | null>(null)
  const [ticket, setTicket] = useState<Ticket | null>(null)

  const [isLoading, setIsLoading] = useState(true)
  const [isRecoveringTicket, setIsRecoveringTicket] = useState(
    () => (studentId !== null ? getStoredActiveTicket(studentId) !== null : false)
  )
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const activeTicketNumberRef = useRef<string | null>(null)
  const isPollingTicketRef = useRef(false)
  const isSubmittingRef = useRef(false)
  const lastErrorWasPollRef = useRef(false)

  const handleAuthError = useCallback((err: unknown): boolean => {
    if (err instanceof ApiError && err.status === 401) {
      onStudentLogout()
      return true
    }
    return false
  }, [onStudentLogout])

  useEffect(() => {
    activeTicketNumberRef.current = ticket?.ticket_number ?? null
  }, [ticket?.ticket_number])

  // Load services and recover any saved active ticket on mount
  useEffect(() => {
    let ignore = false

    async function initDashboard() {
      const savedTicketNumber =
        studentId !== null ? getStoredActiveTicket(studentId) : null

      try {
        const [servicesResult, ticketResult] = await Promise.allSettled([
          fetchServices(),
          savedTicketNumber ? fetchTicket(savedTicketNumber) : Promise.resolve(null),
        ])

        if (ignore) return

        let recoveredTicket: Ticket | null = null
        let recoveryError: string | null = null

        if (savedTicketNumber) {
          if (ticketResult.status === 'fulfilled') {
            recoveredTicket = ticketResult.value
            if (recoveredTicket) {
              activeTicketNumberRef.current = recoveredTicket.ticket_number
              setTicket(recoveredTicket)
              if (isTerminalTicketStatus(recoveredTicket.status)) {
                clearActiveTicket(studentId!)
              }
            }
          } else {
            const reason = ticketResult.reason
            if (handleAuthError(reason)) return
            if (reason instanceof ApiError && reason.status === 403) {
              clearActiveTicket(studentId!)
              recoveryError =
                'This saved ticket cannot be accessed by your account. You can generate a new ticket below.'
            } else if (reason instanceof ApiError && reason.status === 404) {
              clearActiveTicket(studentId!)
              recoveryError =
                'Your saved ticket could not be found. You can generate a new ticket below.'
            } else {
              recoveryError =
                reason instanceof Error
                  ? `${reason.message} Your saved ticket was kept—please refresh to retry recovery.`
                  : 'Unable to recover your saved ticket right now.'
            }
          }
        }

        if (servicesResult.status === 'fulfilled') {
          const loadedServices = servicesResult.value
          setServices(loadedServices)

          if (loadedServices.length > 0) {
            const matchedService = recoveredTicket
              ? loadedServices.find(
                  (service) => service.name === recoveredTicket.service_name
                )
              : undefined
            setSelectedServiceId(
              matchedService ? matchedService.id : loadedServices[0].id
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
          setIsRecoveringTicket(false)
        }
      }
    }

    initDashboard()
    return () => {
      ignore = true
    }
  }, [handleAuthError, studentId])

  const ticketNumber = ticket?.ticket_number ?? null
  const ticketStatus = ticket?.status ?? null

  // Poll active ticket status every 5 seconds until completed or cancelled
  useEffect(() => {
    if (!ticketNumber || !ticketStatus || isTerminalTicketStatus(ticketStatus)) {
      return
    }

    let ignore = false

    async function pollTicket() {
      if (
        ignore ||
        isPollingTicketRef.current ||
        activeTicketNumberRef.current !== ticketNumber
      ) {
        return
      }

      isPollingTicketRef.current = true

      try {
        const latest = await fetchTicket(ticketNumber as string)
        if (ignore || activeTicketNumberRef.current !== ticketNumber) {
          return
        }

        if (isTerminalTicketStatus(latest.status)) {
          clearActiveTicket(studentId!)
        }

        setTicket((prev) => (isSameTicketState(prev, latest) ? prev : latest))

        if (lastErrorWasPollRef.current) {
          lastErrorWasPollRef.current = false
          setError(null)
        }
      } catch (err) {
        if (ignore || activeTicketNumberRef.current !== ticketNumber) {
          return
        }

        if (handleAuthError(err)) return

        if (err instanceof ApiError && err.status === 403) {
          clearActiveTicket(studentId!)
          activeTicketNumberRef.current = null
          lastErrorWasPollRef.current = false
          setTicket(null)
          setError(
            'This saved ticket cannot be accessed by your account. You can generate a new ticket below.'
          )
          return
        }

        if (err instanceof ApiError && err.status === 404) {
          clearActiveTicket(studentId!)
          activeTicketNumberRef.current = null
          lastErrorWasPollRef.current = false
          setTicket(null)
          setError(
            'Your saved ticket is no longer available. You can generate a new ticket below.'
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
        isPollingTicketRef.current = false
      }
    }

    const intervalId = window.setInterval(() => {
      void pollTicket()
    }, QUEUE_POLL_INTERVAL_MS)

    return () => {
      ignore = true
      window.clearInterval(intervalId)
    }
  }, [ticketNumber, ticketStatus, handleAuthError, studentId])

  const selectedService = services.find(
    (service) => service.id === selectedServiceId
  )
  const hasActiveTicket =
    ticket !== null && !isTerminalTicketStatus(ticket.status)
  const activeTicketService = ticket
    ? (services.find((service) => service.name === ticket.service_name) ?? null)
    : null
  const isViewingTicketService = Boolean(
    ticket && selectedService && ticket.service_name === selectedService.name
  )

  function handleSelectService(serviceId: number) {
    lastErrorWasPollRef.current = false
    setSelectedServiceId(serviceId)
    setError(null)

    // Preserve active (waiting/serving) tickets across service switches,
    // but clear completed/cancelled displays when switching to another service.
    if (ticket && isTerminalTicketStatus(ticket.status)) {
      const nextService = services.find((service) => service.id === serviceId)
      if (!nextService || nextService.name !== ticket.service_name) {
        activeTicketNumberRef.current = null
        setTicket(null)
      }
    }
  }

  function handleReturnToActiveTicketService() {
    if (!activeTicketService) return
    lastErrorWasPollRef.current = false
    setSelectedServiceId(activeTicketService.id)
    setError(null)
  }

  // Create a ticket through the backend
  async function joinQueue() {
    if (
      !selectedService ||
      hasActiveTicket ||
      isSubmittingRef.current ||
      isSubmitting ||
      isRecoveringTicket
    ) {
      return
    }

    try {
      isSubmittingRef.current = true
      setIsSubmitting(true)
      lastErrorWasPollRef.current = false
      setError(null)

      const data = await createTicket(selectedService.id)
      activeTicketNumberRef.current = data.ticket_number
      if (!isTerminalTicketStatus(data.status) && studentId !== null) {
        storeActiveTicket(data.ticket_number, studentId)
      }
      setTicket(data)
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
            <span>▣</span> My queue ticket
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

        <section className="stats-grid" aria-label="Queue overview">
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
            <span className="stat-label">Your active ticket</span>
            <strong>{hasActiveTicket ? '01' : '00'}</strong>
            <span className="stat-note">
              {ticket
                ? `${ticket.service_name} · ${getTicketStatusLabel(ticket.status)}`
                : 'No active ticket'}
            </span>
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
                  !service.is_active || isLoading || isRecoveringTicket
                }
                className={`service-card ${
                  selectedServiceId === service.id ? 'selected' : ''
                }`}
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
              </button>
            ))}
          </div>
        </section>

        <section className="queue-panel" id="my-ticket">
          <div className="queue-info">
            <span className="eyebrow">QUEUE REQUEST</span>

            <h2>
              {hasActiveTicket && !isViewingTicketService
                ? 'Active ticket in another queue'
                : ticket && isViewingTicketService
                  ? ticket.status === 'serving'
                    ? 'Your ticket is now serving'
                    : ticket.status === 'completed'
                      ? 'Your visit is completed'
                      : ticket.status === 'cancelled'
                        ? 'Your ticket was cancelled'
                        : 'Your virtual ticket is ready'
                  : 'Ready to join a queue?'}
            </h2>

            <p>
              Selected service:{' '}
              <strong>{selectedService?.name || 'Loading service...'}</strong>
            </p>

            {hasActiveTicket && !isViewingTicketService && ticket && (
              <div className="active-ticket-notice" role="status">
                <p>
                  You already have an active ticket (
                  <strong>{ticket.ticket_number}</strong> ·{' '}
                  {getTicketStatusLabel(ticket.status)}) for{' '}
                  <strong>{ticket.service_name}</strong>. Please finish or wait
                  for this ticket before joining another queue.
                </p>
                {activeTicketService && (
                  <button
                    type="button"
                    className="return-ticket-button"
                    onClick={handleReturnToActiveTicketService}
                  >
                    Return to {ticket.service_name} →
                  </button>
                )}
              </div>
            )}

            {ticket && isViewingTicketService && (
              <div className="ticket-result">
                <div className="ticket-result-header">
                  <span>YOUR TICKET NUMBER</span>
                  <span className={`status-badge status-${ticket.status}`}>
                    {getTicketStatusLabel(ticket.status)}
                  </span>
                </div>
                <strong>{ticket.ticket_number}</strong>
                <small>
                  Status: {getTicketStatusLabel(ticket.status)} · Queue
                  position: {ticket.queue_position}
                </small>
              </div>
            )}
          </div>

          <div className="queue-action">
            <div className="wait-estimate">
              <span>
                {hasActiveTicket && !isViewingTicketService
                  ? `Active wait (${ticket?.service_name})`
                  : 'Estimated waiting time'}
              </span>
              <strong>
                {ticket && (isViewingTicketService || hasActiveTicket)
                  ? `${ticket.estimated_wait_minutes} min`
                  : selectedService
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
                hasActiveTicket ||
                isSubmitting ||
                isRecoveringTicket
              }
            >
              {isRecoveringTicket
                ? 'Restoring ticket...'
                : isSubmitting
                  ? 'Creating ticket...'
                  : hasActiveTicket
                    ? 'Active ticket in progress'
                    : ticket && isViewingTicketService
                      ? 'Generate another ticket'
                      : 'Join virtual queue'}{' '}
              <span>→</span>
            </button>
          </div>
        </section>

        {error && (
          <div role="alert" className="error-message">
            {error}
          </div>
        )}

        <footer className="main-footer">
          <span>© 2026 SMART-Q · University Queue Management Concept</span>
          <span>Built to make university services more accessible.</span>
        </footer>
      </main>
    </div>
  )
}
