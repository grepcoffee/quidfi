import { useState, useRef } from 'react'
import { ChevronLeft, ChevronRight, RotateCcw } from 'lucide-react'
import { useBudget, useSetBudget, type BudgetCategory } from './useBudget'

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

function fmt(val: string) {
  const n = parseFloat(val)
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Math.abs(n))
}

function progressColor(remaining: number, effective: number) {
  if (effective <= 0) return 'bg-zinc-600'
  const pct = remaining / effective
  if (pct < 0) return 'bg-red-500'
  if (pct < 0.1) return 'bg-amber-500'
  return 'bg-emerald-500'
}

function remainingColor(remaining: number) {
  if (remaining < 0) return 'text-red-400'
  if (remaining === 0) return 'text-zinc-400'
  return 'text-emerald-400'
}

interface BudgetInputProps {
  category: BudgetCategory
  year: number
  month: number
}

function BudgetInput({ category, year, month }: BudgetInputProps) {
  const setBudget = useSetBudget()
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(parseFloat(category.budgeted).toFixed(2))
  const inputRef = useRef<HTMLInputElement>(null)

  const commit = () => {
    const amount = parseFloat(value)
    if (isNaN(amount) || amount < 0) {
      setValue(parseFloat(category.budgeted).toFixed(2))
      setEditing(false)
      return
    }
    setBudget.mutate({ category_id: category.category_id, year, month, amount: amount.toFixed(4) })
    setEditing(false)
  }

  if (editing) {
    return (
      <input
        ref={inputRef}
        type="number"
        min="0"
        step="10"
        value={value}
        onChange={e => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={e => { if (e.key === 'Enter') commit(); if (e.key === 'Escape') setEditing(false) }}
        className="w-24 bg-zinc-800 border border-blue-500 rounded px-2 py-0.5 text-sm text-right focus:outline-none"
        autoFocus
      />
    )
  }

  return (
    <button
      onClick={() => { setValue(parseFloat(category.budgeted).toFixed(2)); setEditing(true) }}
      className="w-24 text-right text-sm text-zinc-200 hover:text-white hover:bg-zinc-700 rounded px-2 py-0.5 transition-colors"
      title="Click to edit budget"
    >
      {fmt(category.budgeted)}
    </button>
  )
}

interface GroupRowsProps {
  categories: BudgetCategory[]
  year: number
  month: number
}

function GroupSection({ groupName, categories, year, month }: { groupName: string } & GroupRowsProps) {
  const groupBudgeted = categories.reduce((s, c) => s + parseFloat(c.effective_budget), 0)
  const groupActual = categories.reduce((s, c) => s + parseFloat(c.actual), 0)
  const groupRemaining = groupBudgeted - groupActual

  return (
    <div className="mb-6">
      <div className="flex items-center justify-between px-4 py-2 bg-zinc-800/60 border-b border-zinc-700/50">
        <span className="text-xs font-semibold text-zinc-300 uppercase tracking-wider">{groupName}</span>
        <div className="flex items-center gap-4 text-xs text-zinc-400">
          <span>{fmt(String(groupActual))} of {fmt(String(groupBudgeted))}</span>
          <span className={remainingColor(groupRemaining)}>
            {groupRemaining >= 0 ? fmt(String(groupRemaining)) + ' left' : fmt(String(groupRemaining)) + ' over'}
          </span>
        </div>
      </div>
      {categories.map(cat => {
        const effective = parseFloat(cat.effective_budget)
        const actual = parseFloat(cat.actual)
        const remaining = parseFloat(cat.remaining)
        const rollover = parseFloat(cat.rollover)
        const progressPct = effective > 0 ? Math.min(100, (actual / effective) * 100) : 0
        const isOver = remaining < 0

        return (
          <div key={cat.category_id} className="border-b border-zinc-800/50 hover:bg-zinc-800/20 transition-colors">
            <div className="flex items-center gap-3 px-4 py-2.5">
              <div className="w-40 text-sm text-zinc-200 shrink-0">{cat.category_name}</div>

              <div className="flex items-center gap-1">
                <BudgetInput category={cat} year={year} month={month} />
                {rollover !== 0 && (
                  <span className={`text-[10px] px-1.5 py-0.5 rounded border ${
                    rollover > 0
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                      : 'border-red-500/30 bg-red-500/10 text-red-400'
                  }`} title="Rollover from previous month">
                    <RotateCcw size={8} className="inline mr-0.5" />
                    {rollover > 0 ? '+' : ''}{fmt(cat.rollover)}
                  </span>
                )}
              </div>

              <div className="flex-1 min-w-0">
                <div className="h-1.5 bg-zinc-700 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${progressColor(remaining, effective)}`}
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>

              <div className="w-24 text-right text-sm text-zinc-300 shrink-0">
                {fmt(cat.actual)} <span className="text-zinc-500 text-xs">spent</span>
              </div>

              <div className={`w-24 text-right text-sm shrink-0 ${remainingColor(remaining)}`}>
                {isOver ? '-' : ''}{fmt(cat.remaining)}
                <span className="text-zinc-500 text-xs ml-1">{isOver ? 'over' : 'left'}</span>
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function BudgetPage() {
  const today = new Date()
  const [year, setYear] = useState(today.getFullYear())
  const [month, setMonth] = useState(today.getMonth() + 1)

  const { data, isLoading, error } = useBudget(year, month)

  const prevMonth = () => {
    if (month === 1) { setYear(y => y - 1); setMonth(12) }
    else setMonth(m => m - 1)
  }
  const nextMonth = () => {
    if (month === 12) { setYear(y => y + 1); setMonth(1) }
    else setMonth(m => m + 1)
  }

  const grouped = (data?.categories ?? []).reduce<Record<string, BudgetCategory[]>>((acc, cat) => {
    const g = cat.group_name ?? 'Other'
    acc[g] ??= []
    acc[g].push(cat)
    return acc
  }, {})

  const totalBudgeted = parseFloat(data?.total_budgeted ?? '0')
  const totalActual = parseFloat(data?.total_actual ?? '0')
  const totalRemaining = parseFloat(data?.total_remaining ?? '0')
  const overallPct = totalBudgeted > 0 ? Math.min(100, (totalActual / totalBudgeted) * 100) : 0

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Budget</h1>
          <p className="text-sm text-zinc-400 mt-1">Click any amount to edit. Rollover is calculated from the prior month.</p>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={prevMonth} className="p-2 text-zinc-400 hover:text-white hover:bg-zinc-800 rounded-lg transition-colors">
            <ChevronLeft size={18} />
          </button>
          <span className="text-sm font-medium w-36 text-center">
            {MONTH_NAMES[month - 1]} {year}
          </span>
          <button onClick={nextMonth} className="p-2 text-zinc-400 hover:text-white hover:bg-zinc-800 rounded-lg transition-colors">
            <ChevronRight size={18} />
          </button>
        </div>
      </div>

      {/* Summary bar */}
      <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 mb-6">
        <div className="flex items-end justify-between mb-3">
          <div>
            <p className="text-xs text-zinc-400 mb-1">Total spent</p>
            <p className="text-2xl font-semibold">{fmt(String(totalActual))}</p>
          </div>
          <div className="text-right">
            <p className="text-xs text-zinc-400 mb-1">of {fmt(String(totalBudgeted))} budgeted</p>
            <p className={`text-lg font-medium ${remainingColor(totalRemaining)}`}>
              {totalRemaining >= 0
                ? `${fmt(String(totalRemaining))} remaining`
                : `${fmt(String(totalRemaining))} over budget`}
            </p>
          </div>
        </div>
        <div className="h-2 bg-zinc-700 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all ${progressColor(totalRemaining, totalBudgeted)}`}
            style={{ width: `${overallPct}%` }}
          />
        </div>
      </div>

      {isLoading ? (
        <div className="text-zinc-400 py-8">Loading…</div>
      ) : error ? (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-sm text-red-400">
          Could not load budget data.
        </div>
      ) : (
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
          {/* Column headers */}
          <div className="flex items-center gap-3 px-4 py-2 border-b border-zinc-700 text-xs text-zinc-500 font-medium">
            <div className="w-40 shrink-0">Category</div>
            <div className="w-28 text-right">Budget</div>
            <div className="flex-1">Progress</div>
            <div className="w-24 text-right">Actual</div>
            <div className="w-24 text-right">Remaining</div>
          </div>
          {Object.entries(grouped).map(([group, cats]) => (
            <GroupSection key={group} groupName={group} categories={cats} year={year} month={month} />
          ))}
          {Object.keys(grouped).length === 0 && (
            <div className="text-center py-16 text-zinc-500">
              <p className="text-lg">No categories yet.</p>
              <p className="text-sm mt-1">Seed categories from the Categories page to get started.</p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
