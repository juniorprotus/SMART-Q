export type TicketStatus = 'waiting' | 'serving' | 'completed' | 'cancelled'
export type UserRole = 'student' | 'staff' | 'admin'

export interface Service {
  id: number
  name: string
  description: string
  average_service_minutes: number
  is_active: boolean
}

export interface Ticket {
  ticket_number: string
  service_name: string
  status: string
  queue_position: number
  estimated_wait_minutes: number
  created_at: string
}

export interface StaffTicket extends Ticket {
  id: number
  service_id: number
}

export interface UserProfile {
  id: number
  email: string
  full_name: string
  role: UserRole
  assigned_service_ids: number[]
}

export interface StaffAssignment {
  assignment_id: number
  user_id: number
  service_id: number
  service_name: string
  service_is_active: boolean
}

export interface CreateStaffRequest {
  email: string
  full_name: string
  password: string
}

export interface AssignStaffRequest {
  user_id: number
  service_id: number
}

export interface ServiceAssignmentSummary {
  assignment_id: number
  user_id: number
  email: string
  full_name: string
  role: UserRole
}

export interface AdminService extends Service {
  assignments: ServiceAssignmentSummary[]
}

export interface CreateServiceRequest {
  name: string
  description: string
  average_service_minutes: number
}

export interface UpdateServiceRequest {
  name?: string
  description?: string
  average_service_minutes?: number
}

export interface ServiceStatusUpdateRequest {
  is_active: boolean
}
