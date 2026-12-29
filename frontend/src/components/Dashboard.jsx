import { useEffect, useState } from 'react'
import axios from 'axios'
import WorkoutCalendar from './WorkoutCalendar'
import DayLogModal from './DayLogModal'

const API = import.meta.env.VITE_API_URL || ''

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

function StatCard({ label, value, sub, color = 'text-brand-500' }) {
  return (
    <div className="bg-white rounded-2xl p-4">
      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{label}</p>
      <p className={`text-2xl font-bold ${color}`}>{value ?? '—'}</p>
      {sub && <p className="text-xs text-gray-500 mt-1">{sub}</p>}
    </div>
  )
}

function CalorieRing({ calories, target }) {
  const pct = target ? Math.min((calories / target) * 100, 100) : 0
  const r = 38
  const circ = 2 * Math.PI * r
  const dash = (pct / 100) * circ

  return (
    <div className="bg-white rounded-2xl p-4 flex flex-col items-center gap-2">
      <p className="text-xs text-gray-500 uppercase tracking-wide">Calories Today</p>
      <svg width="100" height="100" className="-rotate-90">
        <circle cx="50" cy="50" r={r} fill="none" stroke="#E5E7EB" strokeWidth="10" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          stroke="#FC4C02"
          strokeWidth="10"
          strokeDasharray={`${dash} ${circ}`}
          strokeLinecap="round"
        />
      </svg>
      <div className="-mt-2 text-center">
        <p className="text-xl font-bold text-brand-500">{calories}</p>
        <p className="text-xs text-gray-500">of {target || '?'} kcal</p>
      </div>
    </div>
  )
}

export default function Dashboard({ userId }) {
  const [data, setData] = useState(null)
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [calendarData, setCalendarData] = useState([])
  const [calYear, setCalYear] = useState(() => new Date().getFullYear())
  const [calMonth, setCalMonth] = useState(() => new Date().getMonth() + 1)
  const [expandedDay, setExpandedDay] = useState(null)
  const [busyDay, setBusyDay] = useState(null)
  const [planError, setPlanError] = useState(null)
  const [todayLogOpen, setTodayLogOpen] = useState(false)
  const [reloadKey, setReloadKey] = useState(0) // bumped after an entry is edited or deleted
  const reload = () => setReloadKey((k) => k + 1)

  useEffect(() => {
    if (!userId) return
    // Fire-and-forget: pulls in any new Strava activities before we load the dashboard data.
    // Ignored on failure (e.g. user hasn't connected Strava) — the backend also debounces
    // repeat calls, so this is safe to run on every dashboard load.
    axios.post(`${API}/strava/sync`).catch(() => {})
  }, [userId])

  useEffect(() => {
    Promise.all([
      axios.get(`${API}/me/progress`),
      axios.get(`${API}/me/logs`),
    ])
      .then(([prog, logsRes]) => {
        setData(prog.data)
        setLogs(logsRes.data)
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [userId, reloadKey])

  useEffect(() => {
    if (!userId) return
    axios
      .get(`${API}/me/workouts/calendar`, {
        params: { year: calYear, month: calMonth },
      })
      .then((res) => setCalendarData(res.data))
      .catch(() => setCalendarData([]))
  }, [userId, calYear, calMonth, reloadKey])

  async function markComplete(day) {
    setBusyDay(day)
    setPlanError(null)
    try {
      await axios.post(`${API}/me/plan/days/${day}/complete`)
      reload()
    } catch (e) {
      setPlanError(e.response?.data?.detail || 'Could not mark workout complete')
    } finally {
      setBusyDay(null)
    }
  }

  async function undoComplete(day, status) {
    setBusyDay(day)
    setPlanError(null)
    try {
      await axios.delete(`${API}/me/logs/${status.date}/entries/${status.plan_entry_id}`)
      reload()
    } catch (e) {
      setPlanError(e.response?.data?.detail || 'Could not undo')
    } finally {
      setBusyDay(null)
    }
  }

  function handleMonthChange(year, month) {
    setCalYear(year)
    setCalMonth(month)
  }

  if (loading) return <div className="m-auto text-gray-400 text-sm">Loading dashboard...</div>
  if (error) return (
    <div className="m-auto text-red-500 text-sm">
      No data yet — start chatting to build your plan!
    </div>
  )

  const goal = data?.user?.goal || {}
  const today = data?.today || {}
  const summary = data?.weekly_summary || {}
  const workoutPlan = data?.current_plan?.workout_plan || {}
  const planDays = data?.current_plan?.days || {}

  return (
    <div className="w-full max-w-4xl mx-auto p-6 flex flex-col gap-6">
      {/* Header */}
      <div>
        <h1 className="text-xl font-bold text-gray-900">Dashboard</h1>
        <p className="text-sm text-gray-500">{data?.user?.name}</p>
      </div>

      {/* Goal banner */}
      {goal.description && (
        <div className="bg-brand-700/20 border border-brand-700/40 rounded-2xl p-4">
          <p className="text-sm text-brand-500 font-medium">Current Goal</p>
          <p className="text-gray-800 mt-1">{goal.description}</p>
          <div className="flex gap-4 mt-2 text-xs text-gray-500">
            {goal.timeline_weeks && <span>{goal.timeline_weeks} week program</span>}
            {goal.workouts_per_week && <span>{goal.workouts_per_week}x/week workouts</span>}
            {goal.daily_calorie_target && <span>{goal.daily_calorie_target} kcal/day target</span>}
          </div>
        </div>
      )}

      {/* Today's stats */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide">Today</h2>
          <button
            onClick={() => setTodayLogOpen(true)}
            className="text-xs text-brand-500 hover:text-brand-700 font-medium"
          >
            Edit today's log
          </button>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <CalorieRing calories={today.calories || 0} target={goal.daily_calorie_target} />
          <StatCard
            label="Protein"
            value={`${today.macros?.protein || 0}g`}
            sub={goal.daily_protein_target_g ? `of ${goal.daily_protein_target_g}g target` : null}
          />
          <StatCard label="Meals Logged" value={today.meals_logged || 0} />
          <StatCard label="Workouts Logged" value={today.workouts_logged || 0} />
        </div>
      </div>

      {/* This week */}
      <div>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">This Week</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <StatCard
            label="Workouts"
            value={
              summary.workouts_planned
                ? `${summary.workouts_completed ?? 0} / ${summary.workouts_planned}`
                : summary.workouts_completed ?? 0
            }
            sub={summary.workouts_planned ? `${summary.planned_so_far} planned so far` : 'days with a workout'}
          />
          <StatCard
            label="Avg Calories"
            value={summary.avg_calories}
            sub={goal.daily_calorie_target ? `target ${goal.daily_calorie_target} kcal` : null}
          />
          <StatCard
            label="Avg Protein"
            value={summary.avg_protein_g != null ? `${summary.avg_protein_g}g` : null}
            sub={goal.daily_protein_target_g ? `target ${goal.daily_protein_target_g}g` : null}
          />
          <StatCard
            label="Days Tracked"
            value={`${summary.days_with_meals ?? 0} / ${summary.days_elapsed ?? 0}`}
            sub="days with meals logged"
          />
        </div>
      </div>

      {/* Weekly log */}
      {logs.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">
            Recent Days
          </h2>
          <div className="bg-white rounded-2xl overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-gray-500 text-xs uppercase">
                  <th className="text-left px-4 py-3">Date</th>
                  <th className="text-right px-4 py-3">Calories</th>
                  <th className="text-right px-4 py-3">Protein</th>
                  <th className="text-right px-4 py-3">Meals</th>
                  <th className="text-right px-4 py-3">Workouts</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.date} className="border-b border-gray-200/50 hover:bg-gray-50">
                    <td className="px-4 py-3 text-gray-700">{log.date}</td>
                    <td className="px-4 py-3 text-right text-brand-500">{log.calories}</td>
                    <td className="px-4 py-3 text-right text-gray-500">{log.macros?.protein || 0}g</td>
                    <td className="px-4 py-3 text-right text-gray-500">{log.meals_count}</td>
                    <td className="px-4 py-3 text-right text-gray-500">{log.workouts_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Workout Calendar */}
      <div>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">
          Workout Calendar
        </h2>
        <WorkoutCalendar
          calendarData={calendarData}
          currentYear={calYear}
          currentMonth={calMonth}
          onMonthChange={handleMonthChange}
          onChanged={reload}
        />
      </div>

      {/* Weekly workout plan */}
      {Object.keys(workoutPlan).length > 0 && (
        <div>
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">
            This Week's Workout Plan
          </h2>
          {planError && <p className="text-xs text-red-500 mb-2">{planError}</p>}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-start">
            {DAYS.map((day) => {
              const dayPlan = workoutPlan[day]
              if (!dayPlan) return null
              const isRest = !dayPlan.exercises || dayPlan.exercises.length === 0
              const expanded = !isRest && expandedDay === day
              const status = planDays[day] || {}
              const done = !isRest && status.completed
              const busy = busyDay === day
              return (
                <div
                  key={day}
                  className={`rounded-2xl p-4 transition-all ${
                    isRest
                      ? 'bg-gray-100/50'
                      : `cursor-pointer border-2 ${
                          done ? 'bg-green-50 border-green-500' : 'bg-white border-transparent'
                        } ${
                          expanded
                            ? `md:col-span-2 ${done ? '' : 'ring-2 ring-brand-500'}`
                            : done ? 'hover:ring-2 hover:ring-green-500' : 'hover:ring-2 hover:ring-brand-500'
                        }`
                  }`}
                  onClick={!isRest ? () => setExpandedDay(expanded ? null : day) : undefined}
                >
                  <div className="flex items-center justify-between mb-2">
                    <p className="text-xs font-semibold text-gray-500 uppercase">{day}</p>
                    {!isRest && (
                      <span className="text-xs bg-brand-700/30 text-brand-500 px-2 py-0.5 rounded-full">
                        {dayPlan.exercises.length} exercises
                      </span>
                    )}
                  </div>
                  <p className={`text-sm font-medium ${isRest ? 'text-gray-400' : 'text-gray-800'}`}>
                    {dayPlan.focus}
                  </p>
                  {!isRest && !expanded && (
                    <ul className="mt-2 flex flex-col gap-1">
                      {dayPlan.exercises.slice(0, 3).map((ex, i) => (
                        <li key={i} className="text-xs text-gray-500">
                          {ex.name} — {ex.sets}×{ex.reps}
                        </li>
                      ))}
                      {dayPlan.exercises.length > 3 && (
                        <li className="text-xs text-gray-400">
                          +{dayPlan.exercises.length - 3} more
                        </li>
                      )}
                    </ul>
                  )}
                  {expanded && (
                    <div className="mt-3" onClick={(e) => e.stopPropagation()}>
                      <ul className="flex flex-col gap-2">
                        {dayPlan.exercises.map((ex, i) => (
                          <li key={i} className="flex justify-between items-center bg-gray-100 rounded-xl px-4 py-3">
                            <span className="text-sm text-gray-800 font-medium">{ex.name}</span>
                            <span className="text-xs text-brand-400 bg-brand-700/20 px-2 py-1 rounded-full">
                              {ex.sets}×{ex.reps}
                            </span>
                          </li>
                        ))}
                      </ul>
                      <div className="mt-4 flex items-center justify-end gap-3">
                        {status.plan_entry_id ? (
                          <button
                            disabled={busy}
                            onClick={() => undoComplete(day, status)}
                            className="text-sm text-gray-500 hover:text-gray-800 font-medium disabled:opacity-50"
                          >
                            {busy ? 'Undoing…' : 'Undo complete'}
                          </button>
                        ) : done ? (
                          <span className="text-xs text-gray-500">A workout is already logged for this day</span>
                        ) : (
                          <button
                            disabled={busy}
                            onClick={() => markComplete(day)}
                            className="bg-brand-500 hover:bg-brand-700 text-white text-sm font-medium px-4 py-2 rounded-xl disabled:opacity-50"
                          >
                            {busy ? 'Saving…' : 'Mark as complete'}
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {todayLogOpen && today.date && (
        <DayLogModal isoDate={today.date} onClose={() => setTodayLogOpen(false)} onChanged={reload} />
      )}

      {!goal.description && Object.keys(workoutPlan).length === 0 && (
        <div className="text-center py-16 text-gray-400">
          <p className="text-lg mb-2">No plan yet</p>
          <p className="text-sm">
            Head to the Chat tab and tell FitAgent your fitness goal to get started.
          </p>
        </div>
      )}
    </div>
  )
}
