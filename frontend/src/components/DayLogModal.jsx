import { useEffect, useState } from 'react'
import axios from 'axios'

const API = import.meta.env.VITE_API_URL || ''

// Editable fields per entry type: [key, label, input type]
const FIELDS = {
  meal: [
    ['name', 'Food', 'text'],
    ['estimated_calories', 'Calories', 'number'],
    ['estimated_protein_g', 'Protein (g)', 'number'],
    ['estimated_carbs_g', 'Carbs (g)', 'number'],
    ['estimated_fat_g', 'Fat (g)', 'number'],
    ['notes', 'Notes', 'text'],
  ],
  workout: [
    ['type', 'Workout', 'text'],
    ['duration_min', 'Minutes', 'number'],
    ['distance_km', 'Distance (km)', 'number'],
    ['exercises_completed', 'Exercises (comma-separated)', 'list'],
    ['notes', 'Notes', 'text'],
  ],
}

function formatDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })
}

function exerciseText(ex) {
  return typeof ex === 'string' ? ex : ex?.name || JSON.stringify(ex)
}

function toDraft(kind, entry) {
  const draft = {}
  for (const [key, , type] of FIELDS[kind]) {
    const v = entry[key]
    draft[key] = type === 'list' ? (v || []).map(exerciseText).join(', ') : v ?? ''
  }
  return draft
}

function fromDraft(kind, draft) {
  const out = {}
  for (const [key, , type] of FIELDS[kind]) {
    const v = draft[key]
    if (type === 'list') out[key] = String(v).split(',').map((s) => s.trim()).filter(Boolean)
    else if (type === 'number') out[key] = v === '' ? null : Number(v)
    else out[key] = v
  }
  return out
}

function EntryRow({ kind, item, editing, busy, onEdit, onCancel, onSave, onDelete }) {
  const entry = item.entry || {}
  const [draft, setDraft] = useState(() => toDraft(kind, entry))
  useEffect(() => {
    if (editing) setDraft(toDraft(kind, entry))
  }, [editing]) // eslint-disable-line react-hooks/exhaustive-deps

  if (editing) {
    return (
      <li className="bg-gray-100 rounded-xl p-4 flex flex-col gap-2">
        {FIELDS[kind].map(([key, label, type]) => (
          <label key={key} className="flex flex-col gap-0.5 text-xs text-gray-500">
            {label}
            <input
              type={type === 'number' ? 'number' : 'text'}
              min={type === 'number' ? 0 : undefined}
              step="any"
              value={draft[key]}
              onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
              className="bg-white border border-gray-200 rounded-lg px-2 py-1.5 text-sm text-gray-900 focus:outline-none focus:border-brand-500"
            />
          </label>
        ))}
        <div className="flex gap-2 mt-1">
          <button
            onClick={() => onSave(fromDraft(kind, draft))}
            disabled={busy}
            className="bg-brand-600 hover:bg-brand-700 disabled:bg-gray-200 disabled:text-gray-400 text-white rounded-lg px-3 py-1.5 text-xs font-medium"
          >
            {busy ? 'Saving…' : 'Save'}
          </button>
          <button onClick={onCancel} disabled={busy} className="text-gray-500 hover:text-gray-900 text-xs px-2">
            Cancel
          </button>
        </div>
      </li>
    )
  }

  const title = kind === 'meal' ? entry.name || 'Meal' : entry.type || 'Workout'
  const details =
    kind === 'meal'
      ? `${entry.estimated_calories ?? 0} kcal · ${entry.estimated_protein_g ?? 0}g P · ${entry.estimated_carbs_g ?? 0}g C · ${entry.estimated_fat_g ?? 0}g F`
      : [entry.duration_min && `${entry.duration_min} min`, entry.distance_km && `${entry.distance_km} km`]
          .filter(Boolean)
          .join(' · ')

  return (
    <li className="bg-gray-100 rounded-xl p-4">
      <div className="flex justify-between items-start gap-3">
        <div className="min-w-0">
          <p className="font-medium text-gray-900 text-sm">
            {title}
            {item.source === 'strava' && <span className="ml-2 text-[10px] text-[#FC4C02]">Strava</span>}
          </p>
          {details && <p className="text-xs text-gray-500 mt-0.5">{details}</p>}
        </div>
        <div className="flex gap-3 shrink-0 text-xs">
          <button onClick={onEdit} disabled={busy} className="text-gray-500 hover:text-brand-500">
            Edit
          </button>
          <button onClick={onDelete} disabled={busy} className="text-gray-500 hover:text-red-500">
            Delete
          </button>
        </div>
      </div>
      {kind === 'workout' && entry.exercises_completed?.length > 0 && (
        <ul className="flex flex-col gap-1 mt-2">
          {entry.exercises_completed.map((ex, j) => (
            <li key={j} className="text-xs text-gray-600">• {exerciseText(ex)}</li>
          ))}
        </ul>
      )}
      {entry.notes && <p className="text-xs text-gray-500 mt-2 italic">{entry.notes}</p>}
    </li>
  )
}

export default function DayLogModal({ isoDate, onClose, onChanged }) {
  const [day, setDay] = useState(null)
  const [error, setError] = useState(null)
  const [editingId, setEditingId] = useState(null)
  const [busyId, setBusyId] = useState(null)

  useEffect(() => {
    axios
      .get(`${API}/me/logs/${isoDate}`)
      .then(({ data }) => setDay(data))
      .catch(() => setError("Couldn't load this day."))
  }, [isoDate])

  async function run(id, request) {
    setBusyId(id)
    setError(null)
    try {
      const { data } = await request()
      setDay(data)
      setEditingId(null)
      onChanged?.()
    } catch (err) {
      setError(err.response?.data?.detail || 'Something went wrong. Please try again.')
    } finally {
      setBusyId(null)
    }
  }

  function save(id, entry) {
    run(id, () => axios.patch(`${API}/me/logs/${isoDate}/entries/${id}`, { entry }))
  }

  function remove(item) {
    const name = item.entry?.name || item.entry?.type || 'this entry'
    if (!window.confirm(`Delete ${name}?`)) return
    run(item.id, () => axios.delete(`${API}/me/logs/${isoDate}/entries/${item.id}`))
  }

  function section(kind, title, items) {
    return (
      <div>
        <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">{title}</h4>
        {items.length === 0 ? (
          <p className="text-gray-400 text-sm">None logged.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {items.map((item) => (
              <EntryRow
                key={item.id}
                kind={kind}
                item={item}
                editing={editingId === item.id}
                busy={busyId === item.id}
                onEdit={() => setEditingId(item.id)}
                onCancel={() => setEditingId(null)}
                onSave={(entry) => save(item.id, entry)}
                onDelete={() => remove(item)}
              />
            ))}
          </ul>
        )}
      </div>
    )
  }

  return (
    <div className="fixed inset-0 bg-gray-900/50 flex items-center justify-center z-50" onClick={onClose}>
      <div
        className="bg-white border border-gray-200 rounded-2xl p-6 w-full max-w-md mx-4 max-h-[80vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-between items-center mb-4">
          <div>
            <h3 className="text-base font-semibold text-gray-900">{formatDate(isoDate)}</h3>
            {day && (
              <p className="text-xs text-gray-500">
                {day.calories} kcal · {day.macros?.protein || 0}g protein
              </p>
            )}
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-900 text-lg leading-none">✕</button>
        </div>

        {error && <p className="text-sm text-red-500 mb-3">{error}</p>}
        {!day && !error && <p className="text-sm text-gray-400 animate-pulse">Loading…</p>}
        {day && (
          <div className="flex flex-col gap-5">
            {section('meal', 'Meals', day.meals)}
            {section('workout', 'Workouts', day.workouts)}
          </div>
        )}
      </div>
    </div>
  )
}
