import { useEffect, useState, type FormEvent } from 'react'
import type { VaultPersona } from '../types'
import { addVaultPersona, deleteVaultPersona, listVaultPersonas } from '../api/client'

const emptyForm = {
  name: '',
  role: 'Seeker',
  login_url: '',
  username: '',
  password: '',
}

export default function VaultManager() {
  const [personas, setPersonas] = useState<VaultPersona[]>([])
  const [form, setForm] = useState(emptyForm)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    loadPersonas()
  }, [])

  async function loadPersonas() {
    try {
      setPersonas(await listVaultPersonas())
    } catch (err: any) {
      setError(err.message || 'Could not load saved personas.')
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    setMessage(null)

    try {
      await addVaultPersona(form)
      setForm(emptyForm)
      setMessage('Persona saved. Password is encrypted in the local vault.')
      await loadPersonas()
    } catch (err: any) {
      setError(err.message || 'Could not save persona.')
    } finally {
      setLoading(false)
    }
  }

  async function handleDelete(name: string) {
    if (!confirm(`Delete persona "${name}"?`)) return
    try {
      await deleteVaultPersona(name)
      await loadPersonas()
    } catch (err: any) {
      setError(err.message || 'Could not delete persona.')
    }
  }

  return (
    <div className="animate-in">
      <div className="page-header">
        <h2>Credential Vault</h2>
        <p>Store local test personas for Phase 3 agent runs. Passwords are never shown after saving.</p>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {message && (
        <div className="card" style={{ marginBottom: 16, borderColor: 'rgba(74,222,128,0.25)', color: 'var(--success)' }}>
          {message}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(320px, 420px) 1fr', gap: 20, alignItems: 'start' }}>
        <form className="card scanner-form" onSubmit={handleSubmit}>
          <div className="card-title">Add or Update Persona</div>

          <div className="field">
            <label>Persona Name</label>
            <input
              type="text"
              value={form.name}
              onChange={e => setForm({ ...form, name: e.target.value })}
              placeholder="Seeker"
              required
            />
          </div>

          <div className="field">
            <label>Role</label>
            <input
              type="text"
              value={form.role}
              onChange={e => setForm({ ...form, role: e.target.value })}
              placeholder="Seeker"
              required
            />
          </div>

          <div className="field">
            <label>Login URL</label>
            <input
              type="url"
              value={form.login_url}
              onChange={e => setForm({ ...form, login_url: e.target.value })}
              placeholder="https://example.com/login"
              required
            />
          </div>

          <div className="field">
            <label>Username / Email</label>
            <input
              type="text"
              value={form.username}
              onChange={e => setForm({ ...form, username: e.target.value })}
              placeholder="user@test.com"
              required
            />
          </div>

          <div className="field">
            <label>Password</label>
            <input
              type="password"
              value={form.password}
              onChange={e => setForm({ ...form, password: e.target.value })}
              placeholder="Stored encrypted"
              required
            />
          </div>

          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading ? 'Saving...' : 'Save Persona'}
          </button>
        </form>

        <div className="card">
          <div className="card-title">Saved Personas ({personas.length})</div>
          {personas.length === 0 ? (
            <div className="empty-state">
              <p>No personas saved yet.</p>
            </div>
          ) : (
            <table className="issues-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Role</th>
                  <th>Username</th>
                  <th>Password</th>
                  <th>Login URL</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {personas.map(persona => (
                  <tr key={persona.name}>
                    <td>{persona.name}</td>
                    <td>{persona.role}</td>
                    <td>{persona.username}</td>
                    <td>{persona.encrypted_password}</td>
                    <td>
                      <a href={persona.login_url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>
                        {persona.login_url}
                      </a>
                    </td>
                    <td>
                      <button className="btn btn-danger" onClick={() => handleDelete(persona.name)}>
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
