import { useEffect, useState } from 'react'
import {
  createStaffUser,
  deactivateUser,
  fetchUsers,
  activateUser,
} from '../api/queueApi'
import type { UserProfile } from '../types/queue'
import { ApiError } from '../api/queueApi'

export function StaffAccounts({
  onStaffLogout,
}: {
  onStaffLogout: () => void
}) {
  const [users, setUsers] = useState<UserProfile[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [newEmail, setNewEmail] = useState('')
  const [newFullName, setNewFullName] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [isCreating, setIsCreating] = useState(false)

  useEffect(() => {
    let ignore = false

    async function loadUsers() {
      setIsLoading(true)
      setError(null)
      try {
        const data = await fetchUsers()
        if (ignore) return
        setUsers(data)
      } catch (err) {
        if (ignore) return
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load staff accounts.'
        )
      } finally {
        if (!ignore) {
          setIsLoading(false)
        }
      }
    }

    loadUsers()
    return () => {
      ignore = true
    }
  }, [])

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    setIsCreating(true)
    try {
      await createStaffUser({
        email: newEmail,
        full_name: newFullName,
        password: newPassword,
      })
      setNewEmail('')
      setNewFullName('')
      setNewPassword('')
      // Reload users to reflect the new account.
      const ignore = false
      async function reloadUsers() {
        setIsLoading(true)
        try {
          const data = await fetchUsers()
          if (ignore) return
          setUsers(data)
        } catch (err) {
          if (ignore) return
          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load staff accounts.'
          )
        } finally {
          if (!ignore) {
            setIsLoading(false)
          }
        }
      }
      reloadUsers()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to create staff account.'
      )
    } finally {
      setIsCreating(false)
    }
  }

  const handleActivate = async (user: UserProfile) => {
    setError(null)
    try {
      await activateUser(user.id)
      const ignore = false
      async function reloadUsers() {
        setIsLoading(true)
        try {
          const data = await fetchUsers()
          if (ignore) return
          setUsers(data)
        } catch (err) {
          if (ignore) return
          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load staff accounts.'
          )
        } finally {
          if (!ignore) {
            setIsLoading(false)
          }
        }
      }
      reloadUsers()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to activate user.'
      )
    }
  }

  const handleDeactivate = async (user: UserProfile) => {
    setError(null)
    try {
      await deactivateUser(user.id)
      const ignore = false
      async function reloadUsers() {
        setIsLoading(true)
        try {
          const data = await fetchUsers()
          if (ignore) return
          setUsers(data)
        } catch (err) {
          if (ignore) return
          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load staff accounts.'
          )
        } finally {
          if (!ignore) {
            setIsLoading(false)
          }
        }
      }
      reloadUsers()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      if (err instanceof ApiError && err.status === 403) {
        setError('Cannot deactivate this account.')
      } else if (err instanceof ApiError && err.status === 409) {
        setError('This account is already inactive.')
      } else {
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to deactivate user.'
        )
      }
    }
  }

  if (isLoading) {
    return <p>Loading staff accounts...</p>
  }

  return (
    <section className="staff-service-bar" aria-label="Staff accounts">
      <div className="section-heading">
        <div>
          <span className="eyebrow">STAFF ACCOUNTS</span>
          <h2>Manage staff accounts</h2>
          <p>
            Create staff accounts and activate or deactivate existing accounts.
          </p>
        </div>
      </div>

      {error && <div role="alert" className="error-message">{error}</div>}

      <form onSubmit={handleCreate} noValidate style={{ marginBottom: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr auto', gap: 10, alignItems: 'end' }}>
          <div>
            <label
              htmlFor="admin-new-email"
              style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
            >
              Email
            </label>
            <input
              id="admin-new-email"
              type="email"
              autoComplete="email"
              required
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="staff@example.edu"
              style={{
                width: '100%',
                padding: '10px 14px',
                border: '1px solid #d7e0ec',
                borderRadius: 7,
                fontSize: '12px',
                boxSizing: 'border-box',
              }}
            />
          </div>
          <div>
            <label
              htmlFor="admin-new-full-name"
              style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
            >
              Full name
            </label>
            <input
              id="admin-new-full-name"
              type="text"
              autoComplete="name"
              required
              value={newFullName}
              onChange={(e) => setNewFullName(e.target.value)}
              placeholder="Queue Staff"
              style={{
                width: '100%',
                padding: '10px 14px',
                border: '1px solid #d7e0ec',
                borderRadius: 7,
                fontSize: '12px',
                boxSizing: 'border-box',
              }}
            />
          </div>
          <div>
            <label
              htmlFor="admin-new-password"
              style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
            >
              Password (min 8 chars)
            </label>
            <input
              id="admin-new-password"
              type="password"
              autoComplete="new-password"
              required
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              style={{
                width: '100%',
                padding: '10px 14px',
                border: '1px solid #d7e0ec',
                borderRadius: 7,
                fontSize: '12px',
                boxSizing: 'border-box',
              }}
            />
          </div>
          <button type="submit" className="join-button" disabled={isCreating}>
            {isCreating ? 'Creating...' : 'Create Staff'}
          </button>
        </div>
      </form>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 10 }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '1px solid #e6ebf2' }}>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Email</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Full name</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Role</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Assigned services</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr
                key={user.id}
                style={{ borderBottom: '1px solid #f0f2f5' }}
              >
                <td style={{ padding: '10px 12px' }}>{user.email}</td>
                <td style={{ padding: '10px 12px' }}>{user.full_name}</td>
                <td style={{ padding: '10px 12px' }}>{user.role}</td>
                <td style={{ padding: '10px 12px' }}>
                  {user.assigned_service_ids.length > 0
                    ? user.assigned_service_ids.join(', ')
                    : '—'}
                </td>
                <td style={{ padding: '10px 12px' }}>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      onClick={() => handleActivate(user)}
                      style={{
                        padding: '6px 10px',
                        border: '1px solid #12b7d3',
                        background: '#e8f7fa',
                        color: '#078aa5',
                        borderRadius: 7,
                        fontSize: '11px',
                        fontWeight: 700,
                        cursor: 'pointer',
                      }}
                    >
                      Activate
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeactivate(user)}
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
                      Deactivate
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr>
                <td colSpan={5} style={{ padding: '20px', textAlign: 'center', color: '#8290a4' }}>
                  No staff accounts found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
