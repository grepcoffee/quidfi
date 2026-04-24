import { useState } from 'react'
import { Plus, Pencil, Trash2, Target } from 'lucide-react'
import { useGoals, useCreateGoal, useUpdateGoal, useDeleteGoal } from './useGoals'
import type { SavingsGoal } from '@/lib/types'

const COLORS = [
  '#6366f1', '#8b5cf6', '#ec4899', '#f43f5e',
  '#f97316', '#eab308', '#22c55e', '#14b8a6', '#3b82f6',
]

function fmt(amount: string) {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(
    parseFloat(amount),
  )
}

function pct(current: string, target: string) {
  const t = parseFloat(target)
  if (t === 0) return 0
  return Math.min(100, (parseFloat(current) / t) * 100)
}

function daysUntil(dateStr: string) {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const d = new Date(dateStr + 'T00:00:00')
  return Math.round((d.getTime() - today.getTime()) / 86400000)
}

interface GoalFormData {
  name: string
  target_amount: string
  current_amount: string
  target_date: string
  color: string
  account_id: string
}

const emptyForm = (): GoalFormData => ({
  name: '',
  target_amount: '',
  current_amount: '0',
  target_date: '',
  color: '#6366f1',
  account_id: '',
})

interface GoalModalProps {
  initial?: GoalFormData
  onSave: (data: GoalFormData) => void
  onClose: () => void
  saving: boolean
}

function GoalModal({ initial, onSave, onClose, saving }: GoalModalProps) {
  const [form, setForm] = useState<GoalFormData>(initial ?? emptyForm())
  const set = (k: keyof GoalFormData, v: string) => setForm((f) => ({ ...f, [k]: v }))

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl shadow-2xl w-full max-w-md mx-4 p-6 space-y-4">
        <h2 className="text-lg font-semibold text-white">{initial ? 'Edit Goal' : 'New Goal'}</h2>

        <div className="space-y-3">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Name</label>
            <input
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white"
              value={form.name}
              onChange={(e) => set('name', e.target.value)}
              placeholder="Emergency fund"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Target amount</label>
              <input
                type="number"
                min="0"
                step="0.01"
                className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white"
                value={form.target_amount}
                onChange={(e) => set('target_amount', e.target.value)}
                placeholder="10000"
              />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Current saved</label>
              <input
                type="number"
                min="0"
                step="0.01"
                className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white"
                value={form.current_amount}
                onChange={(e) => set('current_amount', e.target.value)}
                placeholder="0"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Target date (optional)</label>
            <input
              type="date"
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-white"
              value={form.target_date}
              onChange={(e) => set('target_date', e.target.value)}
            />
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-2">Color</label>
            <div className="flex gap-2 flex-wrap">
              {COLORS.map((c) => (
                <button
                  key={c}
                  onClick={() => set('color', c)}
                  style={{ background: c }}
                  className={`w-7 h-7 rounded-full transition-transform ${
                    form.color === c ? 'ring-2 ring-white ring-offset-2 ring-offset-zinc-900 scale-110' : ''
                  }`}
                />
              ))}
            </div>
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-zinc-400 hover:text-white transition-colors"
          >
            Cancel
          </button>
          <button
            disabled={!form.name || !form.target_amount || saving}
            onClick={() => onSave(form)}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-lg disabled:opacity-50 transition-colors"
          >
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>
    </div>
  )
}

function GoalCard({ goal, onEdit, onDelete }: { goal: SavingsGoal; onEdit: () => void; onDelete: () => void }) {
  const progress = pct(goal.current_amount, goal.target_amount)
  const remaining = parseFloat(goal.target_amount) - parseFloat(goal.current_amount)
  const done = remaining <= 0

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-5 space-y-4">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div
            className="w-3 h-3 rounded-full shrink-0 mt-0.5"
            style={{ background: goal.color }}
          />
          <h3 className="text-white font-medium">{goal.name}</h3>
        </div>
        <div className="flex gap-1">
          <button
            onClick={onEdit}
            className="p-1.5 text-zinc-500 hover:text-white rounded-lg hover:bg-zinc-800 transition-colors"
          >
            <Pencil size={14} />
          </button>
          <button
            onClick={onDelete}
            className="p-1.5 text-zinc-500 hover:text-red-400 rounded-lg hover:bg-zinc-800 transition-colors"
          >
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      {/* Progress bar */}
      <div>
        <div className="flex justify-between text-xs text-zinc-400 mb-1.5">
          <span>{fmt(goal.current_amount)}</span>
          <span>{fmt(goal.target_amount)}</span>
        </div>
        <div className="h-2 bg-zinc-800 rounded-full overflow-hidden">
          <div
            className="h-full rounded-full transition-all"
            style={{ width: `${progress}%`, background: goal.color }}
          />
        </div>
        <div className="flex justify-between items-center mt-1.5">
          <span className="text-xs text-zinc-500">{progress.toFixed(0)}% complete</span>
          {done ? (
            <span className="text-xs text-green-400 font-medium">Goal reached!</span>
          ) : (
            <span className="text-xs text-zinc-500">{fmt(remaining.toFixed(2))} to go</span>
          )}
        </div>
      </div>

      {goal.target_date && (
        <div className="text-xs text-zinc-500">
          {(() => {
            const d = daysUntil(goal.target_date)
            if (d < 0) return <span className="text-red-400">Past target date</span>
            return <span>Target: {goal.target_date} ({d} days)</span>
          })()}
        </div>
      )}
    </div>
  )
}

export function GoalsPage() {
  const { data: goals = [], isLoading } = useGoals()
  const createGoal = useCreateGoal()
  const updateGoal = useUpdateGoal()
  const deleteGoal = useDeleteGoal()

  const [showCreate, setShowCreate] = useState(false)
  const [editing, setEditing] = useState<SavingsGoal | null>(null)

  function handleCreate(form: GoalFormData) {
    createGoal.mutate(
      {
        name: form.name,
        target_amount: form.target_amount,
        current_amount: form.current_amount || '0',
        target_date: form.target_date || null,
        color: form.color,
        account_id: form.account_id || null,
      },
      { onSuccess: () => setShowCreate(false) },
    )
  }

  function handleUpdate(form: GoalFormData) {
    if (!editing) return
    updateGoal.mutate(
      {
        id: editing.id,
        name: form.name,
        target_amount: form.target_amount,
        current_amount: form.current_amount,
        target_date: form.target_date || null,
        color: form.color,
        account_id: form.account_id || null,
      },
      { onSuccess: () => setEditing(null) },
    )
  }

  const totalSaved = goals.reduce((s, g) => s + parseFloat(g.current_amount), 0)
  const totalTarget = goals.reduce((s, g) => s + parseFloat(g.target_amount), 0)

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Savings Goals</h1>
          <p className="text-zinc-400 text-sm mt-1">Track progress toward your financial targets</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-lg transition-colors"
        >
          <Plus size={16} />
          New Goal
        </button>
      </div>

      {/* Summary */}
      {goals.length > 0 && (
        <div className="grid grid-cols-3 gap-4">
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <p className="text-xs text-zinc-400">Total saved</p>
            <p className="text-xl font-semibold text-white mt-1">{fmt(totalSaved.toFixed(2))}</p>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <p className="text-xs text-zinc-400">Total target</p>
            <p className="text-xl font-semibold text-white mt-1">{fmt(totalTarget.toFixed(2))}</p>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <p className="text-xs text-zinc-400">Overall progress</p>
            <p className="text-xl font-semibold text-white mt-1">
              {totalTarget > 0 ? ((totalSaved / totalTarget) * 100).toFixed(0) : 0}%
            </p>
          </div>
        </div>
      )}

      {isLoading ? (
        <p className="text-zinc-400 text-sm">Loading…</p>
      ) : goals.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
          <Target size={32} className="mx-auto mb-3 opacity-40" />
          <p className="text-sm">No savings goals yet. Create one to start tracking.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {goals.map((goal) => (
            <GoalCard
              key={goal.id}
              goal={goal}
              onEdit={() => setEditing(goal)}
              onDelete={() => {
                if (confirm(`Delete "${goal.name}"?`)) deleteGoal.mutate(goal.id)
              }}
            />
          ))}
        </div>
      )}

      {showCreate && (
        <GoalModal
          onSave={handleCreate}
          onClose={() => setShowCreate(false)}
          saving={createGoal.isPending}
        />
      )}
      {editing && (
        <GoalModal
          initial={{
            name: editing.name,
            target_amount: editing.target_amount,
            current_amount: editing.current_amount,
            target_date: editing.target_date ?? '',
            color: editing.color,
            account_id: editing.account_id ?? '',
          }}
          onSave={handleUpdate}
          onClose={() => setEditing(null)}
          saving={updateGoal.isPending}
        />
      )}
    </div>
  )
}
