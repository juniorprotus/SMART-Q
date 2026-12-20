import { useCallback, useEffect, useState } from 'react'
import {
  createAssignment,
  fetchAssignments,
  fetchServices,
  fetchUsers,
  removeAssignment,
} from '../api/queueApi'
import type { Service, StaffAssignment, UserProfile } from '../types/queue'
import { ApiError } from '../api/queueApi'

export function ServiceAssignments({
  onStaffLogout,
}: {
  onStaffLogout: () => void
}) {
  const [users, setUsers] = useState<UserProfile[]>([])
  const [services, setServices] = useState<Service[]>([])
  const [assignments, setAssignments] = useState<StaffAssignment[]>([])
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [newServiceId, setNewServiceId] = useState<number | null>(null)
  const [isCreating, setIsCreating] = useState(false)

  useEffect(() => {
    let ignore = false

    async function loadReferenceData() {
      setIsLoading(true)
      setError(null)
      try {
        const [userData, serviceData] = await Promise.all([
          fetchUsers(),
          fetchServices(),
        ])
        if (ignore) return
        setUsers(userData)
        setServices(serviceData)
      } catch (err) {
        if (ignore) return
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load users and services.'
        )
      } finally {
        if (!ignore) {
          setIsLoading(false)
        }
      }
    }

    loadReferenceData()
    return () => {
      ignore = true
    }
  }, [])

  const loadAssignments = useCallback(async (userId: number) => {
    setError(null)
    try {
      const data = await fetchAssignments(userId)
      setAssignments(data)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load assignments.'
      )
    }
  }, [])

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    if (!selectedUserId || !newServiceId) return
    setIsCreating(true)
    try {
      await createAssignment({ user_id: selectedUserId, service_id: newServiceId })
      setNewServiceId(null)
      if (selectedUserId) {
        await loadAssignments(selectedUserId)
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to create service assignment.'
      )
    } finally {
      setIsCreating(false)
    }
  }

  const handleRemove = async (assignmentId: number) => {
    setError(null)
    try {
      await removeAssignment(assignmentId)
      if (selectedUserId) {
        await loadAssignments(selectedUserId)
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      if (err instanceof ApiError && err.status === 404) {
        setError('Assignment not found.')
      } else {
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to remove assignment.'
        )
      }
    }
  }

  const staffUsers = users.filter((u) => u.role === 'staff')
  const selectedUser = users.find((u) => u.id === selectedUserId)

  if (isLoading) {
    return <p>Loading users and services...</p>
  }

  return (
    <section className="staff-service-bar" aria-label="Service assignments">
      <div className="section-heading">
        <div>
          <span className="eyebrow">SERVICE ASSIGNMENTS</span>
          <h2>Assign staff to services</h2>
          <p>
            Select a staff member, then assign or remove services. Staff can
            only access services they are assigned to.
          </p>
        </div>
      </div>

      {error && <div role="alert" className="error-message">{error}</div>}

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20, marginBottom: 20 }}>
        <div style={{ background: '#fff', border: '1px solid #e6ebf2', borderRadius: 12, padding: 17 }}>
          <span className="eyebrow" style={{ display: 'block', marginBottom: 10 }}>Select staff member</span>
          <select
            value={selectedUserId ?? ''}
            onChange={(e) => {
              const id = e.target.value ? Number(e.target.value) : null
              setSelectedUserId(id)
              if (id) {
                setNewServiceId(null)
                setAssignments([])
                void loadAssignments(id)
              } else {
                setAssignments([])
              }
            }}
            style={{
              width: '100%',
              padding: '10px 14px',
              border: '1px solid #d7e0ec',
              borderRadius: 7,
              fontSize: '12px',
              boxSizing: 'border-box',
            }}
          >
            <option value="">-- Select staff --</option>
            {staffUsers.map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name} ({u.email})
              </option>
            ))}
          </select>
          {selectedUser && (
            <p style={{ marginTop: 10, fontSize: '11px', color: '#8290a4' }}>
              Assigned services: {selectedUser.assigned_service_ids.join(', ') || '—'}
            </p>
          )}
        </div>

        {selectedUserId && (
          <div style={{ background: '#fff', border: '1px solid #e6ebf2', borderRadius: 12, padding: 17, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <span className="eyebrow" style={{ display: 'block', marginBottom: 10 }}>Assign service</span>
            <form onSubmit={handleCreate} noValidate style={{ display: 'flex', gap: 10 }}>
              <select
                value={newServiceId ?? ''}
                onChange={(e) => setNewServiceId(e.target.value ? Number(e.target.value) : null)}
                style={{
                  flex: 1,
                  padding: '10px 14px',
                  border: '1px solid #d7e0ec',
                  borderRadius: 7,
                  fontSize: '12px',
                  boxSizing: 'border-box',
                }}
              >
                <option value="">-- Select service --</option>
                {services.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.average_service_minutes} min avg)
                  </option>
                ))}
              </select>
              <button type="submit" className="join-button" disabled={isCreating || !newServiceId}>
                {isCreating ? 'Creating...' : 'Assign'}
              </button>
            </form>
          </div>
        )}
      </div>

      {selectedUserId && (
        <div>
          <span className="eyebrow" style={{ display: 'block', marginBottom: 10, marginTop: 10 }}>
            Current assignments for {selectedUser?.full_name}
          </span>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 8 }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid #e6ebf2' }}>
                  <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Service</th>
                  <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Status</th>
                  <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {assignments.map((a) => (
                  <tr key={a.assignment_id} style={{ borderBottom: '1px solid #f0f2f5' }}>
                    <td style={{ padding: '10px 12px' }}>{a.service_name}</td>
                    <td style={{ padding: '10px 12px' }}>
                      <span
                        style={{
                          display: 'inline-block',
                          padding: '2px 8px',
                          borderRadius: 999,
                          fontSize: '10px',
                          fontWeight: 800,
                          background: a.service_is_active ? '#e9f8f2' : '#fdecec',
                          color: a.service_is_active ? '#126b4e' : '#9f2626',
                        }}
                      >
                        {a.service_is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <button
                        type="button"
                        onClick={() => handleRemove(a.assignment_id)}
                        style={{
                          padding: '6px 10px',
                          border: '1px solid #f0c2c2',
                          background: '#fff5f5',
                          color: '#b42b2b',
                          borderRadius: 7,
                          fontSize: '11px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
                {assignments.length === 0 && (
                  <tr>
                    <td colSpan={3} style={{ padding: '20px', textAlign: 'center', color: '#8290a4' }}>
                      No service assignments.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  )
}
