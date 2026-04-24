import { useState } from 'react'
import { ChevronDown, ChevronRight, Plus, Sparkles, X } from 'lucide-react'
import { useCategoriesWithPayees, useReclassifyPayee, useCreateCategory, useSeedCategories, useCategorizeUncategorized } from './useCategories'
import type { CategoryWithPayees, PayeeSummary } from './useCategories'

const TYPE_COLORS: Record<string, string> = {
  income: 'text-green-400 bg-green-500/10 border-green-500/30',
  expense: 'text-red-400 bg-red-500/10 border-red-500/30',
  transfer: 'text-blue-400 bg-blue-500/10 border-blue-500/30',
}

function formatAmount(n: number) {
  const fmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Math.abs(n))
  return (n < 0 ? '-' : '+') + fmt
}

// Payees that are credits/refunds regardless of category (money coming back)
const CREDIT_HINTS = ['credit', 'refund', 'return', 'reward', 'cashback']

function effectiveAmount(rawAmount: number, type: string | null, payee = ''): number {
  const looksLikeCredit = CREDIT_HINTS.some(h => payee.toLowerCase().includes(h))
  if (type === 'income' || looksLikeCredit) return Math.abs(rawAmount)
  if (type === 'expense' || type === 'transfer') return -Math.abs(rawAmount)
  return rawAmount
}

function amountColor(n: number): string {
  return n < 0 ? 'text-red-400' : 'text-green-400'
}

interface PayeeRowProps {
  payee: PayeeSummary
  currentCategoryId: string | null
  categoryType: string | null
  categories: CategoryWithPayees[]
  allCategories: { id: string; name: string; group_name: string | null }[]
}

function PayeeRow({ payee, currentCategoryId, categoryType, allCategories }: PayeeRowProps) {
  const reclassify = useReclassifyPayee()
  const [pending, setPending] = useState(false)

  const handleChange = async (e: React.ChangeEvent<HTMLSelectElement>) => {
    const newId = e.target.value
    if (!newId || newId === currentCategoryId) return
    setPending(true)
    try {
      await reclassify.mutateAsync({ payee: payee.payee, new_category_id: newId })
    } finally {
      setPending(false)
    }
  }

  return (
    <tr className="border-b border-zinc-800/40 hover:bg-zinc-800/20 transition-colors">
      <td className="px-4 py-2.5 text-sm font-medium text-zinc-200">
        {payee.payee || <span className="text-zinc-500 italic">—</span>}
      </td>
      <td className="px-4 py-2.5 text-sm text-zinc-400 text-right tabular-nums">{payee.tx_count}</td>
      <td className={`px-4 py-2.5 text-sm text-right tabular-nums font-mono ${amountColor(effectiveAmount(parseFloat(String(payee.total_amount)), categoryType, payee.payee))}`}>
        {formatAmount(effectiveAmount(parseFloat(String(payee.total_amount)), categoryType, payee.payee))}
      </td>
      <td className="px-4 py-2.5">
        <select
          value={currentCategoryId ?? ''}
          onChange={handleChange}
          disabled={pending}
          className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-2 py-1 text-xs focus:outline-none focus:border-blue-500 disabled:opacity-50"
        >
          <option value="">Uncategorized</option>
          {allCategories.map(c => (
            <option key={c.id} value={c.id}>
              {c.group_name ? `${c.group_name} / ${c.name}` : c.name}
            </option>
          ))}
        </select>
      </td>
    </tr>
  )
}

interface CategoryCardProps {
  category: CategoryWithPayees
  allCategories: CategoryWithPayees[]
}

function CategoryCard({ category, allCategories }: CategoryCardProps) {
  const [expanded, setExpanded] = useState(category.id === null)

  const flatCategories = allCategories
    .filter(c => c.id !== null)
    .map(c => ({ id: c.id as string, name: c.name, group_name: c.group_name }))
    .sort((a, b) => {
      const ga = a.group_name ?? ''
      const gb = b.group_name ?? ''
      return ga.localeCompare(gb) || a.name.localeCompare(b.name)
    })

  const totalAmount = category.payees.reduce(
    (sum, p) => sum + effectiveAmount(parseFloat(String(p.total_amount)), category.type, p.payee),
    0,
  )
  const totalTx = category.payees.reduce((sum, p) => sum + p.tx_count, 0)
  const isUncategorized = category.id === null

  return (
    <div className={`bg-zinc-900 border rounded-xl overflow-hidden ${isUncategorized ? 'border-amber-500/30' : 'border-zinc-800'}`}>
      <button
        className="w-full flex items-center justify-between px-5 py-4 hover:bg-zinc-800/40 transition-colors text-left"
        onClick={() => setExpanded(e => !e)}
      >
        <div className="flex items-center gap-3">
          {expanded ? <ChevronDown size={15} className="text-zinc-400" /> : <ChevronRight size={15} className="text-zinc-400" />}
          <div>
            <div className="flex items-center gap-2">
              {category.group_name && (
                <span className="text-xs text-zinc-500">{category.group_name} /</span>
              )}
              <span className={`font-medium ${isUncategorized ? 'text-amber-300' : 'text-white'}`}>
                {category.name}
              </span>
              {category.type && (
                <span className={`text-[10px] px-1.5 py-0.5 rounded border ${TYPE_COLORS[category.type] ?? 'text-zinc-400 bg-zinc-800 border-zinc-700'}`}>
                  {category.type}
                </span>
              )}
            </div>
            <div className="text-xs text-zinc-500 mt-0.5">
              {category.payees.length} payee{category.payees.length !== 1 ? 's' : ''} · {totalTx} transaction{totalTx !== 1 ? 's' : ''}
            </div>
          </div>
        </div>
        <span className={`text-sm font-mono font-medium ${amountColor(totalAmount)}`}>
          {totalTx > 0 ? formatAmount(totalAmount) : '—'}
        </span>
      </button>

      {expanded && category.payees.length > 0 && (
        <div className="border-t border-zinc-800">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-zinc-500 text-xs border-b border-zinc-800">
                <th className="px-4 py-2 text-left font-medium">Payee</th>
                <th className="px-4 py-2 text-right font-medium">Txns</th>
                <th className="px-4 py-2 text-right font-medium">Total</th>
                <th className="px-4 py-2 text-left font-medium w-52">Category</th>
              </tr>
            </thead>
            <tbody>
              {category.payees.map(p => (
                <PayeeRow
                  key={p.payee}
                  payee={p}
                  currentCategoryId={category.id}
                  categoryType={category.type}
                  categories={allCategories}
                  allCategories={flatCategories}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {expanded && category.payees.length === 0 && (
        <div className="border-t border-zinc-800 px-5 py-4 text-sm text-zinc-500">
          No transactions in this category.
        </div>
      )}
    </div>
  )
}

const TYPE_LABELS = { income: 'Income', expense: 'Expense', transfer: 'Transfer' }

interface NewCategoryModalProps {
  existingGroups: string[]
  onClose: () => void
}

function NewCategoryModal({ existingGroups, onClose }: NewCategoryModalProps) {
  const create = useCreateCategory()
  const [name, setName] = useState('')
  const [group, setGroup] = useState(existingGroups[0] ?? '')
  const [customGroup, setCustomGroup] = useState('')
  const [type, setType] = useState<'income' | 'expense' | 'transfer'>('expense')
  const [useCustom, setUseCustom] = useState(false)

  const finalGroup = useCustom ? customGroup.trim() : group

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    await create.mutateAsync({ name: name.trim(), group_name: finalGroup || null, type })
    onClose()
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-6 w-full max-w-sm shadow-xl">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-semibold">New Category</h2>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Name</label>
            <input
              autoFocus
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="e.g. Coffee & Cafes"
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Group</label>
            {!useCustom ? (
              <div className="flex gap-2">
                <select
                  value={group}
                  onChange={e => setGroup(e.target.value)}
                  className="flex-1 bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                >
                  <option value="">No group</option>
                  {existingGroups.map(g => <option key={g} value={g}>{g}</option>)}
                </select>
                <button
                  type="button"
                  onClick={() => setUseCustom(true)}
                  className="px-3 py-2 text-xs border border-zinc-700 rounded-lg hover:bg-zinc-800 text-zinc-400 hover:text-white transition-colors"
                >
                  New
                </button>
              </div>
            ) : (
              <div className="flex gap-2">
                <input
                  autoFocus
                  value={customGroup}
                  onChange={e => setCustomGroup(e.target.value)}
                  placeholder="e.g. Pets"
                  className="flex-1 bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setUseCustom(false)}
                  className="px-3 py-2 text-xs border border-zinc-700 rounded-lg hover:bg-zinc-800 text-zinc-400 hover:text-white transition-colors"
                >
                  Pick
                </button>
              </div>
            )}
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Type</label>
            <div className="flex gap-2">
              {(['expense', 'income', 'transfer'] as const).map(t => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setType(t)}
                  className={`flex-1 py-2 rounded-lg text-sm border transition-colors ${
                    type === t
                      ? t === 'income' ? 'border-green-500/60 bg-green-500/15 text-green-300'
                        : t === 'transfer' ? 'border-blue-500/60 bg-blue-500/15 text-blue-300'
                        : 'border-red-500/60 bg-red-500/15 text-red-300'
                      : 'border-zinc-700 text-zinc-400 hover:bg-zinc-800'
                  }`}
                >
                  {TYPE_LABELS[t]}
                </button>
              ))}
            </div>
          </div>
          <div className="flex gap-3 pt-1">
            <button type="button" onClick={onClose} className="flex-1 py-2 rounded-lg border border-zinc-700 text-sm hover:bg-zinc-800 transition-colors">Cancel</button>
            <button type="submit" disabled={!name.trim() || create.isPending} className="flex-1 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50">
              {create.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function CategoriesPage() {
  const { data: categoriesWithPayees, isLoading, error } = useCategoriesWithPayees()
  const [groupFilter, setGroupFilter] = useState<string>('all')
  const [showNewModal, setShowNewModal] = useState(false)
  const [categorizeMsg, setCategorizeMsg] = useState<string | null>(null)
  const seed = useSeedCategories()
  const categorize = useCategorizeUncategorized()

  const groups = categoriesWithPayees
    ? Array.from(new Set(
        categoriesWithPayees
          .filter(c => c.id !== null && c.group_name)
          .map(c => c.group_name as string)
      )).sort()
    : []

  const filtered = categoriesWithPayees
    ? categoriesWithPayees.filter(c => {
        if (c.id === null) return true // always show uncategorized
        if (groupFilter === 'all') return true
        return c.group_name === groupFilter
      })
    : []

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Categories</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Reassigning a payee updates all its transactions and trains future categorization.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {groups.length > 0 && (
            <select
              value={groupFilter}
              onChange={e => setGroupFilter(e.target.value)}
              className="bg-zinc-900 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            >
              <option value="all">All groups</option>
              {groups.map(g => <option key={g} value={g}>{g}</option>)}
            </select>
          )}
          <button
            onClick={async () => {
              const res = await categorize.mutateAsync()
              setCategorizeMsg(`${res.updated} categorized`)
              setTimeout(() => setCategorizeMsg(null), 4000)
            }}
            disabled={categorize.isPending}
            className="flex items-center gap-2 border border-emerald-600/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20 px-4 py-2 rounded-lg text-sm font-medium transition-colors disabled:opacity-50"
          >
            <Sparkles size={15} />
            {categorize.isPending ? 'Categorizing…' : 'Categorize all'}
          </button>
          <button
            onClick={() => seed.mutate()}
            disabled={seed.isPending}
            title="Add any missing default categories"
            className="flex items-center gap-2 border border-zinc-700 px-4 py-2 rounded-lg text-sm hover:bg-zinc-800 transition-colors disabled:opacity-50 text-zinc-300"
          >
            {seed.isPending ? 'Seeding…' : 'Seed defaults'}
          </button>
          <button
            onClick={() => setShowNewModal(true)}
            className="flex items-center gap-2 bg-blue-600 hover:bg-blue-500 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <Plus size={15} /> New Category
          </button>
        </div>
      </div>

      {categorizeMsg && (
        <div className="mb-4 text-sm text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-4 py-2">
          {categorizeMsg}
        </div>
      )}

      {isLoading && <div className="text-zinc-400 py-8">Loading…</div>}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-sm text-red-400">
          Could not load categories.
        </div>
      )}

      {!isLoading && !error && filtered.length === 0 && (
        <div className="text-center py-16 text-zinc-500">No categories found.</div>
      )}

      <div className="space-y-3">
        {filtered.map(cat => (
          <CategoryCard
            key={cat.id ?? '__uncategorized__'}
            category={cat}
            allCategories={categoriesWithPayees ?? []}
          />
        ))}
      </div>

      {showNewModal && (
        <NewCategoryModal
          existingGroups={groups}
          onClose={() => setShowNewModal(false)}
        />
      )}
    </div>
  )
}
