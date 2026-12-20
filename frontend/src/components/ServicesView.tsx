import { useEffect, useState } from 'react'
import { fetchServices } from '../api/queueApi'
import type { Service } from '../types/queue'

export function ServicesView() {
  const [services, setServices] = useState<Service[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let ignore = false

    async function loadServices() {
      setIsLoading(true)
      setError(null)
      try {
        const data = await fetchServices()
        if (ignore) return
        setServices(data)
      } catch (err) {
        if (ignore) return
        setError(err instanceof Error ? err.message : 'Unable to load services.')
      } finally {
        if (!ignore) {
          setIsLoading(false)
        }
      }
    }

    loadServices()
    return () => {
      ignore = true
    }
  }, [])

  if (isLoading) {
    return <p>Loading services...</p>
  }

  return (
    <section className="staff-service-bar" aria-label="Services">
      <div className="section-heading">
        <div>
          <span className="eyebrow">SERVICES</span>
          <h2>University services</h2>
          <p>
            Read-only view of active services. Staff can only access services
            they are assigned to via Service Assignments.
          </p>
        </div>
      </div>

      {error && <div role="alert" className="error-message">{error}</div>}

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 10 }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '1px solid #e6ebf2' }}>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Name</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Description</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Avg service time</th>
              <th style={{ padding: '10px 12px', fontSize: '11px', fontWeight: 800, color: '#8290a4' }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {services.map((service) => (
              <tr key={service.id} style={{ borderBottom: '1px solid #f0f2f5' }}>
                <td style={{ padding: '10px 12px' }}>{service.name}</td>
                <td style={{ padding: '10px 12px' }}>{service.description}</td>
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
              </tr>
            ))}
            {services.length === 0 && (
              <tr>
                <td colSpan={4} style={{ padding: '20px', textAlign: 'center', color: '#8290a4' }}>
                  No services available.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
