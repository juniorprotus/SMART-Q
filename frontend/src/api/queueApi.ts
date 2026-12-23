import type {
  AdminService,
  AssignStaffRequest,
  CreateServiceRequest,
  CreateStaffRequest,
  Service,
  ServiceStatusUpdateRequest,
  UpdateServiceRequest,
  StaffAssignment,
  StaffTicket,
  Ticket,
  TicketStatus,
  UserProfile,
} from '../types/queue'

export const API_BASE_URL = 'http://127.0.0.1:8000'
export const QUEUE_POLL_INTERVAL_MS = 5000
export const STAFF_ASSIGNMENT_REFRESH_INTERVAL_MS = 30000
export const STAFF_TOKEN_STORAGE_KEY = 'smartq_staff_token'
export const STAFF_ROLE_STORAGE_KEY = 'smartq_staff_role'
export const STAFF_ASSIGNED_SERVICE_IDS_STORAGE_KEY = 'smartq_staff_assigned_service_ids'
export const STAFF_FULL_NAME_STORAGE_KEY = 'smartq_staff_full_name'
export const STUDENT_TOKEN_STORAGE_KEY = 'smartq_student_token'
export const STUDENT_ROLE_STORAGE_KEY = 'smartq_student_role'
export const STUDENT_FULL_NAME_STORAGE_KEY = 'smartq_student_full_name'
export const STUDENT_ID_STORAGE_KEY = 'smartq_student_id'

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

export function getStoredStaffToken(): string | null {
  try {
    const value = window.localStorage.getItem(STAFF_TOKEN_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStaffToken(token: string): void {
  try {
    window.localStorage.setItem(STAFF_TOKEN_STORAGE_KEY, token)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStaffToken(): void {
  try {
    window.localStorage.removeItem(STAFF_TOKEN_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStaffRole(): string | null {
  try {
    const value = window.localStorage.getItem(STAFF_ROLE_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStaffRole(role: string): void {
  try {
    window.localStorage.setItem(STAFF_ROLE_STORAGE_KEY, role)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStaffRole(): void {
  try {
    window.localStorage.removeItem(STAFF_ROLE_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStaffAssignedServiceIds(): number[] {
  try {
    const raw = window.localStorage.getItem(
      STAFF_ASSIGNED_SERVICE_IDS_STORAGE_KEY
    )
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

export function storeStaffAssignedServiceIds(ids: number[]): void {
  try {
    window.localStorage.setItem(
      STAFF_ASSIGNED_SERVICE_IDS_STORAGE_KEY,
      JSON.stringify(ids)
    )
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStaffAssignedServiceIds(): void {
  try {
    window.localStorage.removeItem(STAFF_ASSIGNED_SERVICE_IDS_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStaffFullName(): string | null {
  try {
    const value = window.localStorage.getItem(STAFF_FULL_NAME_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStaffFullName(fullName: string): void {
  try {
    window.localStorage.setItem(STAFF_FULL_NAME_STORAGE_KEY, fullName)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStaffFullName(): void {
  try {
    window.localStorage.removeItem(STAFF_FULL_NAME_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStudentToken(): string | null {
  try {
    const value = window.localStorage.getItem(STUDENT_TOKEN_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStudentToken(token: string): void {
  try {
    window.localStorage.setItem(STUDENT_TOKEN_STORAGE_KEY, token)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStudentToken(): void {
  try {
    window.localStorage.removeItem(STUDENT_TOKEN_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStudentRole(): string | null {
  try {
    const value = window.localStorage.getItem(STUDENT_ROLE_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStudentRole(role: string): void {
  try {
    window.localStorage.setItem(STUDENT_ROLE_STORAGE_KEY, role)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStudentRole(): void {
  try {
    window.localStorage.removeItem(STUDENT_ROLE_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStudentFullName(): string | null {
  try {
    const value = window.localStorage.getItem(STUDENT_FULL_NAME_STORAGE_KEY)
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeStudentFullName(fullName: string): void {
  try {
    window.localStorage.setItem(STUDENT_FULL_NAME_STORAGE_KEY, fullName)
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStudentFullName(): void {
  try {
    window.localStorage.removeItem(STUDENT_FULL_NAME_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredStudentId(): number | null {
  try {
    const value = window.localStorage.getItem(STUDENT_ID_STORAGE_KEY)
    const trimmed = value?.trim()
    if (!trimmed) return null
    const parsed = Number(trimmed)
    return Number.isNaN(parsed) ? null : parsed
  } catch {
    return null
  }
}

export function storeStudentId(userId: number): void {
  try {
    window.localStorage.setItem(STUDENT_ID_STORAGE_KEY, String(userId))
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStudentId(): void {
  try {
    window.localStorage.removeItem(STUDENT_ID_STORAGE_KEY)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStoredActiveTicket(studentId: number): string | null {
  try {
    const value = window.localStorage.getItem(
      `smartq_active_ticket_${studentId}`
    )
    const trimmed = value?.trim()
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function storeActiveTicket(ticketNumber: string, ownerId: number): void {
  try {
    window.localStorage.setItem(
      `smartq_active_ticket_${ownerId}`,
      ticketNumber
    )
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearActiveTicket(studentId: number): void {
  try {
    window.localStorage.removeItem(`smartq_active_ticket_${studentId}`)
  } catch {
    // Ignore restricted context errors
  }
}

export function getStudentAuthHeaders(): HeadersInit | undefined {
  const token = getStoredStudentToken()
  return token ? { Authorization: `Bearer ${token}` } : undefined
}

export function getStaffAuthHeaders(): HeadersInit | undefined {
  const token = getStoredStaffToken()
  return token ? { Authorization: `Bearer ${token}` } : undefined
}

export interface StaffLoginResponse {
  access_token: string
  token_type: string
  user: UserProfile
}

export function loginStaff(
  email: string,
  password: string
): Promise<StaffLoginResponse> {
  return requestJson<StaffLoginResponse>(
    '/api/auth/login',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password }),
    },
    'Invalid email or password.',
  )
}

export interface RegisterStudentRequest {
  email: string
  full_name: string
  university_id: string
  password: string
  confirm_password: string
}

export interface RegisterStudentResponse {
  id: number
  email: string
  full_name: string
  role: string
  assigned_service_ids: number[]
}

export function loginStudent(
  email: string,
  password: string
): Promise<StaffLoginResponse> {
  return requestJson<StaffLoginResponse>(
    '/api/auth/login',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password }),
    },
    'Invalid email or password.',
  )
}

export function registerStudent(
  data: RegisterStudentRequest
): Promise<RegisterStudentResponse> {
  return requestJson<RegisterStudentResponse>(
    '/api/auth/register',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        email: data.email,
        full_name: data.full_name,
        password: data.password,
        university_id: data.university_id,
      }),
    },
    'Unable to create account. Please try again.'
  )
}

async function requestJson<T>(
  path: string,
  options: RequestInit | undefined,
  fallbackError: string,
  authenticated = false,
  clearOnAuthFail?: 'student' | 'staff'
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, options)
  const data = await parseJsonSafe(response)

  if (authenticated && response.status === 401) {
    if (clearOnAuthFail === 'student') {
      clearStudentToken()
    } else {
      clearStaffToken()
    }
  }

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

export function fetchStaffProfile(): Promise<UserProfile> {
  return requestJson<UserProfile>(
    '/api/auth/me',
    { headers: getStaffAuthHeaders() },
    'Unable to load staff profile.',
    true,
    'staff'
  )
}

export function createTicket(serviceId: number): Promise<Ticket> {
  return requestJson<Ticket>(
    '/api/tickets',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getStudentAuthHeaders(),
      },
      body: JSON.stringify({ service_id: serviceId }),
    },
    'Unable to generate your ticket.',
    true,
    'student'
  )
}

export function fetchMyTickets(): Promise<Ticket[]> {
  return requestJson<Ticket[]>(
    '/api/tickets/my',
    { headers: getStudentAuthHeaders() },
    'Unable to load your tickets.',
    true,
    'student'
  )
}

export function fetchTicket(ticketNumber: string): Promise<Ticket> {
  return requestJson<Ticket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}`,
    { headers: getStudentAuthHeaders() },
    'Unable to refresh your ticket status.',
    true,
    'student'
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
    { headers: getStaffAuthHeaders() },
    `Unable to load ${status} tickets.`,
    true,
    'staff'
  )
}

export function callNextTicket(serviceId: number): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/services/${serviceId}/call-next`,
    {
      method: 'POST',
      headers: getStaffAuthHeaders(),
    },
    'Unable to call the next waiting student.',
    true,
    'staff'
  )
}

export function completeTicket(ticketNumber: string): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}/complete`,
    {
      method: 'PATCH',
      headers: getStaffAuthHeaders(),
    },
    'Unable to mark the ticket as completed.',
    true,
    'staff'
  )
}

export function cancelTicket(ticketNumber: string): Promise<StaffTicket> {
  return requestJson<StaffTicket>(
    `/api/tickets/${encodeURIComponent(ticketNumber)}/cancel`,
    {
      method: 'PATCH',
      headers: getStaffAuthHeaders(),
    },
    'Unable to cancel the waiting ticket.',
    true,
    'staff'
  )
}

export interface AdminUserListParams {
  search?: string
  role?: string
  is_active?: boolean
}

export function fetchUsers(
  params: AdminUserListParams = {}
): Promise<UserProfile[]> {
  const searchParams = new URLSearchParams()
  if (params.search) {
    searchParams.set('search', params.search)
  }
  if (params.role) {
    searchParams.set('role', params.role)
  }
  if (params.is_active !== undefined) {
    searchParams.set('is_active', String(params.is_active))
  }
  const query = searchParams.toString() ? `?${searchParams.toString()}` : ''
  return requestJson<UserProfile[]>(
    `/api/admin/users${query}`,
    { headers: getStaffAuthHeaders() },
    'Unable to load staff accounts.',
    true,
    'staff'
  )
}

export function createStaffUser(
  data: CreateStaffRequest
): Promise<UserProfile> {
  return requestJson<UserProfile>(
    '/api/admin/users',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getStaffAuthHeaders(),
      },
      body: JSON.stringify(data),
    },
    'Unable to create staff account.',
    true,
    'staff'
  )
}

export function activateUser(userId: number): Promise<UserProfile> {
  return requestJson<UserProfile>(
    `/api/admin/users/${userId}/activate`,
    {
      method: 'PATCH',
      headers: getStaffAuthHeaders(),
    },
    'Unable to activate user.',
    true,
    'staff'
  )
}

export function deactivateUser(userId: number): Promise<UserProfile> {
  return requestJson<UserProfile>(
    `/api/admin/users/${userId}/deactivate`,
    {
      method: 'PATCH',
      headers: getStaffAuthHeaders(),
    },
    'Unable to deactivate user.',
    true,
    'staff'
  )
}

export function fetchAssignments(
  userId: number
): Promise<StaffAssignment[]> {
  return requestJson<StaffAssignment[]>(
    `/api/admin/users/${userId}/assignments`,
    { headers: getStaffAuthHeaders() },
    'Unable to load service assignments.',
    true,
    'staff'
  )
}

export function createAssignment(
  data: AssignStaffRequest
): Promise<StaffAssignment> {
  return requestJson<StaffAssignment>(
    '/api/admin/assignments',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getStaffAuthHeaders(),
      },
      body: JSON.stringify(data),
    },
    'Unable to create service assignment.',
    true,
    'staff'
  )
}

export function removeAssignment(assignmentId: number): Promise<void> {
  return requestJson<void>(
    `/api/admin/assignments/${assignmentId}`,
    {
      method: 'DELETE',
      headers: getStaffAuthHeaders(),
    },
    'Unable to remove service assignment.',
    true,
    'staff'
  )
}

export function fetchAdminServices(): Promise<AdminService[]> {
  return requestJson<AdminService[]>(
    '/api/admin/services',
    { headers: getStaffAuthHeaders() },
    'Unable to load services.',
    true,
    'staff'
  )
}

export function createService(
  data: CreateServiceRequest
): Promise<AdminService> {
  return requestJson<AdminService>(
    '/api/admin/services',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getStaffAuthHeaders(),
      },
      body: JSON.stringify(data),
    },
    'Unable to create service.',
    true,
    'staff'
  )
}

export function updateService(
  serviceId: number,
  data: UpdateServiceRequest
): Promise<AdminService> {
  return requestJson<AdminService>(
    `/api/admin/services/${serviceId}`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...getStaffAuthHeaders(),
      },
      body: JSON.stringify(data),
    },
    'Unable to update service.',
    true,
    'staff'
  )
}

export function setServiceActive(
  serviceId: number,
  isActive: boolean
): Promise<AdminService> {
  return requestJson<AdminService>(
    `/api/admin/services/${serviceId}/status`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...getStaffAuthHeaders(),
      },
      body: JSON.stringify({ is_active: isActive } satisfies ServiceStatusUpdateRequest),
    },
    'Unable to update service status.',
    true,
    'staff'
  )
}