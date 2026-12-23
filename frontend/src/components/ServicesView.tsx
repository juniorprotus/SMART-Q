import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import {
  ApiError,
  createService,
  fetchAdminServices,
  setServiceActive,
  updateService,
} from '../api/queueApi'
import type {
  AdminService,
  CreateServiceRequest,
  UpdateServiceRequest,
} from '../types/queue'

const MIN_DURATION = 1
const MAX_DURATION = 1440
const MAX_NAME = 100
const MAX_DESCRIPTION = 255

interface ServiceFormState {
  name: string
  description: string
  average_service_minutes: string
}

const emptyForm = (): ServiceFormState => ({
  name: '',
  description: '',
  average_service_minutes: '',
})

export function ServicesView({
  onStaffLogout,
}: {
  onStaffLogout: () => void
}) {
  const [services, setServices] = useState<AdminService[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [listError, setListError] = useState<string | null>(null)
  const [successMessage, setSuccessMessage] = useState<string | null>(null)

  const [showCreateForm, setShowCreateForm] = useState(false)
  const [createForm, setCreateForm] = useState<ServiceFormState>(emptyForm)
  const [createSubmitting, setCreateSubmitting] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const [editing, setEditing] = useState<AdminService | null>(null)
  const [editForm, setEditForm] = useState<ServiceFormState>(emptyForm)
  const [updateSubmitting, setUpdateSubmitting] = useState(false)
  const [updateError, setUpdateError] = useState<string | null>(null)

  const [pendingDeactivate, setPendingDeactivate] =
    useState<AdminService | null>(null)
  const [statusSubmittingId, setStatusSubmittingId] = useState<number | null>(
    null
  )
  const [statusError, setStatusError] = useState<string | null>(null)

  const loadServices = useCallback(async () => {
    setListError(null)
    try {
      const data = await fetchAdminServices()
      setServices(data)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setListError(
        err instanceof Error ? err.message : 'Unable to load services.'
      )
    }
  }, [onStaffLogout])

  useEffect(() => {
    let ignore = false
    async function load() {
      setIsLoading(true)
      await loadServices()
      if (!ignore) setIsLoading(false)
    }
    void load()
    return () => {
      ignore = true
    }
  }, [loadServices])

  const validateForm = (form: ServiceFormState): string | null => {
    const name = form.name.trim()
    const description = form.description.trim()
    const minutes = Number(form.average_service_minutes)
    if (!name) return 'Service name is required.'
    if (name.length > MAX_NAME)
      return `Service name must be ${MAX_NAME} characters or fewer.`
    if (description.length > MAX_DESCRIPTION)
      return `Description must be ${MAX_DESCRIPTION} characters or fewer.`
    if (
      !Number.isInteger(minutes) ||
      minutes < MIN_DURATION ||
      minutes > MAX_DURATION
    ) {
      return `Average service duration must be a whole number between ${MIN_DURATION} and ${MAX_DURATION} minutes.`
    }
    return null
  }

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault()
    setCreateError(null)
    setSuccessMessage(null)
    const validation = validateForm(createForm)
    if (validation) {
      setCreateError(validation)
      return
    }
    const payload: CreateServiceRequest = {
      name: createForm.name.trim(),
      description: createForm.description.trim(),
      average_service_minutes: Number(createForm.average_service_minutes),
    }
    setCreateSubmitting(true)
    try {
      await createService(payload)
      setCreateForm(emptyForm())
      setShowCreateForm(false)
      await loadServices()
      setSuccessMessage('Service created successfully.')
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setCreateError(
        err instanceof Error ? err.message : 'Unable to create service.'
      )
    } finally {
      setCreateSubmitting(false)
    }
  }

  const startEdit = (service: AdminService) => {
    setSuccessMessage(null)
    setEditing(service)
    setEditForm({
      name: service.name,
      description: service.description,
      average_service_minutes: String(service.average_service_minutes),
    })
    setUpdateError(null)
  }

  const handleUpdate = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!editing) return
    setUpdateError(null)
    setSuccessMessage(null)

    const name = editForm.name.trim()
    const description = editForm.description.trim()
    const minutes = Number(editForm.average_service_minutes)

    const validation = validateForm(editForm)
    if (validation) {
      setUpdateError(validation)
      return
    }

    const changes: UpdateServiceRequest = {}
    if (name !== editing.name) changes.name = name
    if (description !== editing.description) changes.description = description
    if (minutes !== editing.average_service_minutes) {
      changes.average_service_minutes = minutes
    }
    if (Object.keys(changes).length === 0) {
      setUpdateError('No changes to save.')
      return
    }

    setUpdateSubmitting(true)
    try {
      await updateService(editing.id, changes)
      setEditing(null)
      await loadServices()
      setSuccessMessage('Service updated successfully.')
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setUpdateError(
        err instanceof Error ? err.message : 'Unable to update service.'
      )
    } finally {
      setUpdateSubmitting(false)
    }
  }

  const requestDeactivate = (service: AdminService) => {
    setSuccessMessage(null)
    setStatusError(null)
    setPendingDeactivate(service)
  }

  const cancelDeactivate = () => {
    setPendingDeactivate(null)
    setStatusError(null)
  }

  const runStatusChange = async (service: AdminService, isActive: boolean) => {
    setStatusSubmittingId(service.id)
    setStatusError(null)
    setSuccessMessage(null)
    try {
      await setServiceActive(service.id, isActive)
      setPendingDeactivate(null)
      await loadServices()
      setSuccessMessage(
        isActive ? 'Service activated successfully.' : 'Service deactivated successfully.'
      )
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onStaffLogout()
        return
      }
      setStatusError(
        err instanceof Error ? err.message : 'Unable to update service status.'
      )
    } finally {
      setStatusSubmittingId(null)
    }
  }

  const confirmDeactivate = () => {
    if (pendingDeactivate) {
      void runStatusChange(pendingDeactivate, false)
    }
  }

  const isBusy =
    createSubmitting || updateSubmitting || statusSubmittingId !== null

  if (isLoading) {
    return <p>Loading services...</p>
  }

  return (
    <section className="staff-service-bar" aria-label="Service management">
      <div className="section-heading">
        <div>
          <span className="eyebrow">SERVICES</span>
          <h2>University services</h2>
          <p>
            Create and maintain university services, update their details, and
            activate or deactivate them. Students can only book active services.
          </p>
        </div>
        <button
          type="button"
          className="join-button"
          onClick={() => {
            setSuccessMessage(null)
            setShowCreateForm((prev) => !prev)
            setCreateError(null)
          }}
          disabled={isBusy}
        >
          {showCreateForm ? 'Cancel' : 'Add Service'}
        </button>
      </div>

      {listError && (
        <div role="alert" className="error-message">
          {listError}{' '}
          <button
            type="button"
            className="secondary-button"
            onClick={() => void loadServices()}
            style={{ marginLeft: 8 }}
          >
            Retry
          </button>
        </div>
      )}

      {successMessage && (
        <div role="status" className="success-message">
          {successMessage}
        </div>
      )}

      {showCreateForm && (
        <form
          onSubmit={handleCreate}
          noValidate
          style={{
            background: '#fff',
            border: '1px solid #e6ebf2',
            borderRadius: 12,
            padding: 17,
            marginTop: 16,
          }}
        >
          <span className="eyebrow" style={{ display: 'block', marginBottom: 10 }}>
            Add service
          </span>
          {createError && (
            <div role="alert" className="error-message" style={{ marginBottom: 12 }}>
              {createError}
            </div>
          )}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: 12,
            }}
          >
            <div>
              <label
                htmlFor="service-name"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Name (max {MAX_NAME})
              </label>
              <input
                id="service-name"
                type="text"
                required
                maxLength={MAX_NAME}
                value={createForm.name}
                onChange={(e) =>
                  setCreateForm((prev) => ({ ...prev, name: e.target.value }))
                }
                style={inputStyle}
              />
            </div>
            <div>
              <label
                htmlFor="service-duration"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Avg duration (min, {MIN_DURATION}-{MAX_DURATION})
              </label>
              <input
                id="service-duration"
                type="number"
                required
                min={MIN_DURATION}
                max={MAX_DURATION}
                step={1}
                value={createForm.average_service_minutes}
                onChange={(e) =>
                  setCreateForm((prev) => ({
                    ...prev,
                    average_service_minutes: e.target.value,
                  }))
                }
                style={inputStyle}
              />
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <label
                htmlFor="service-description"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Description (max {MAX_DESCRIPTION}, optional)
              </label>
              <textarea
                id="service-description"
                maxLength={MAX_DESCRIPTION}
                rows={2}
                value={createForm.description}
                onChange={(e) =>
                  setCreateForm((prev) => ({
                    ...prev,
                    description: e.target.value,
                  }))
                }
                style={{ ...inputStyle, resize: 'vertical' }}
              />
            </div>
          </div>
          <div style={{ marginTop: 12 }}>
            <button
              type="submit"
              className="join-button"
              disabled={createSubmitting}
            >
              {createSubmitting ? 'Creating...' : 'Create Service'}
            </button>
          </div>
        </form>
      )}

      {editing && (
        <form
          onSubmit={handleUpdate}
          noValidate
          style={{
            background: '#fff',
            border: '1px solid #e6ebf2',
            borderRadius: 12,
            padding: 17,
            marginTop: 16,
          }}
        >
          <span className="eyebrow" style={{ display: 'block', marginBottom: 10 }}>
            Edit service
          </span>
          {updateError && (
            <div role="alert" className="error-message" style={{ marginBottom: 12 }}>
              {updateError}
            </div>
          )}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: 12,
            }}
          >
            <div>
              <label
                htmlFor="edit-service-name"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Name (max {MAX_NAME})
              </label>
              <input
                id="edit-service-name"
                type="text"
                required
                maxLength={MAX_NAME}
                value={editForm.name}
                onChange={(e) =>
                  setEditForm((prev) => ({ ...prev, name: e.target.value }))
                }
                style={inputStyle}
              />
            </div>
            <div>
              <label
                htmlFor="edit-service-duration"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Avg duration (min, {MIN_DURATION}-{MAX_DURATION})
              </label>
              <input
                id="edit-service-duration"
                type="number"
                required
                min={MIN_DURATION}
                max={MAX_DURATION}
                step={1}
                value={editForm.average_service_minutes}
                onChange={(e) =>
                  setEditForm((prev) => ({
                    ...prev,
                    average_service_minutes: e.target.value,
                  }))
                }
                style={inputStyle}
              />
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <label
                htmlFor="edit-service-description"
                style={{ display: 'block', marginBottom: 6, fontSize: '11px', fontWeight: 800, color: '#20304a' }}
              >
                Description (max {MAX_DESCRIPTION}, optional)
              </label>
              <textarea
                id="edit-service-description"
                maxLength={MAX_DESCRIPTION}
                rows={2}
                value={editForm.description}
                onChange={(e) =>
                  setEditForm((prev) => ({
                    ...prev,
                    description: e.target.value,
                  }))
                }
                style={{ ...inputStyle, resize: 'vertical' }}
              />
            </div>
          </div>
          <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
            <button
              type="submit"
              className="join-button"
              disabled={updateSubmitting}
            >
              {updateSubmitting ? 'Saving...' : 'Save Changes'}
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => {
                setEditing(null)
                setUpdateError(null)
              }}
              disabled={updateSubmitting}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {pendingDeactivate && (
        <div
          role="alert"
          style={{
            background: '#fff5f5',
            border: '1px solid #f0c2c2',
            borderRadius: 10,
            padding: 14,
            marginTop: 16,
          }}
        >
          <strong>Deactivate “{pendingDeactivate.name}”?</strong>{' '}
          Existing tickets and staff assignments will be kept. Students will not
          be able to book this service until it is reactivated.
          <div style={{ marginTop: 10, display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="join-button"
              onClick={confirmDeactivate}
              disabled={statusSubmittingId !== null}
            >
              {statusSubmittingId === pendingDeactivate.id
                ? 'Deactivating...'
                : 'Confirm Deactivate'}
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={cancelDeactivate}
              disabled={statusSubmittingId !== null}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {statusError && (
        <div role="alert" className="error-message" style={{ marginTop: 16 }}>
          {statusError}
        </div>
      )}

      <div style={{ overflowX: 'auto', marginTop: 16 }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '1px solid #e6ebf2' }}>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Name</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Description</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Avg time</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Status</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Assigned staff</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {services.map((service) => {
              const rowBusy = statusSubmittingId !== null
              return (
                <tr key={service.id} style={{ borderBottom: '1px solid #f0f2f5', verticalAlign: 'top' }}>
                  <td style={{ padding: '10px 12px' }}>{service.name}</td>
                  <td style={{ padding: '10px 12px' }}>{service.description || '—'}</td>
                  <td style={{ padding: '10px 12px' }}>{service.average_service_minutes} min</td>
                  <td style={{ padding: '10px 12px' }}>
                    <span
                      style={{
                        display: 'inline-block',
                        padding: '2px 8px',
                        borderRadius: 999,
                        fontSize: '10px',
                        fontWeight: 800,
                        background: service.is_active ? '#e9f8f2' : '#fdecec',
                        color: service.is_active ? '#126b4e' : '#9f2626',
                      }}
                    >
                      {service.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    {service.assignments.length > 0
                      ? service.assignments
                          .map((a) => a.full_name)
                          .join(', ')
                      : '—'}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => startEdit(service)}
                        disabled={isBusy}
                      >
                        Edit
                      </button>
                      {service.is_active ? (
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={() => requestDeactivate(service)}
                          disabled={rowBusy}
                          style={{ color: '#b42b2b', borderColor: '#f0c2c2' }}
                        >
                          Deactivate
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={() => void runStatusChange(service, true)}
                          disabled={rowBusy}
                          style={{ color: '#078aa5', borderColor: '#bfe6ee' }}
                        >
                          {statusSubmittingId === service.id
                            ? 'Activating...'
                            : 'Activate'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
            {services.length === 0 && (
              <tr>
                <td colSpan={6} style={{ padding: '20px', textAlign: 'center', color: '#8290a4' }}>
                  No services yet. Use “Add Service” to create one.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}

const inputStyle: CSSProperties = {
  width: '100%',
  padding: '10px 14px',
  border: '1px solid #d7e0ec',
  borderRadius: 7,
  fontSize: '12px',
  boxSizing: 'border-box',
  fontFamily: 'inherit',
}