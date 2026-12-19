export type TicketStatus = 'waiting' | 'serving' | 'completed' | 'cancelled'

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
