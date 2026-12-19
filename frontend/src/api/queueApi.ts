import type {
  Service,
  StaffTicket,
  Ticket,
  TicketStatus,
} from '../types/queue'

export const API_BASE_URL = 'http://127.0.0.1:8000'
export const QUEUE_POLL_INTERVAL_MS = 5000

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function parseJsonSafe(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

async function requestJson<T>(
  path: string,
  options: RequestInit | undefined,
  fallbackError: string
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, options)
  const data = await parseJsonSafe(response)

  if (!response.ok) {
    const detail =
      data &&
      typeof data === 'object' &&
      'detail' in data &&
      typeof (data as { detail: unknown }).detail === 'string'
        ? (data as { detail: string }).detail
        : null
    throw new ApiError(detail || fallbackError, response.status)
  }

  return data as T
}

export function fetchServices(): Promise<Service[]> {
  return requestJson<Service[]>(
    '/api/services',
    undefined,
    'Unable to load university services.'
  )
}

export function createTicket(serviceId: number): Promise<Ticket> {
  return requestJson<Ticket>(
    '/api/tickets',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ service_id: serviceId }),
    },
    'Unable to generate your ticket.'
  )
}

export function fetchTicket(ticketNumber: string): Promise<Ticket> {
  return requestJson<Ticket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}`,
    undefined,
    'Unable to refresh your ticket status.'
  )
}

export function fetchTickets(
  serviceId: number,
  status: TicketStatus
): Promise<StaffTicket[]> {
  const params = new URLSearchParams({
    service_id: String(serviceId),
    status,
  })
  return requestJson<StaffTicket[]>(
    `/api/tickets?${params.toString()}`,
    undefined,
    `Unable to load ${status} tickets.`
  )
}

export function callNextTicket(serviceId: number): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/services/${serviceId}/call-next`,
    { method: 'POST' },
    'Unable to call the next waiting student.'
  )
}

export function completeTicket(ticketNumber: string): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}/complete`,
    { method: 'PATCH' },
    'Unable to mark the ticket as completed.'
  )
}

export function cancelTicket(ticketNumber: string): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}/cancel`,
    { method: 'PATCH' },
    'Unable to cancel the waiting ticket.'
  )
}
