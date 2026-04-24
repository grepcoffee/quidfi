import { useState } from 'react'
import { Plus, Pencil, Trash2, X, ArrowRight } from 'lucide-react'
import { useRules, useCreateRule, useUpdateRule, useDeleteRule, parseRegex, type RuleForm, type MatchType } from './useRules'
import { useCategories } from '@/features/categories/useCategories'
import type { Rule } from '@/lib/types'

const MATCH_LABELS: Record<MatchType, string> = {
  contains: 'contains',
  starts_with: 'starts with',
  exact: 'is exactly',
}

const MATCH_COLORS: Record<MatchType, string> = {
  contains: 'bg-purple-500/10 text-purple-300 border-purple-500/30',
  starts_with: 'bg-blue-500/10 text-blue-300 border-blue-500/30',
  exact: 'bg-zinc-700 text-zinc-300 border-zinc-600',
}

interface RuleModalProps {
  rule?: Rule
  onClose: () => void
}

function RuleModal({ rule, onClose }: RuleModalProps) {
  const { data: categories } = useCategories()
  const create = useCreateRule()
  const update = useUpdateRule()

  const parsed = rule?.match_payee_regex ? parseRegex(rule.match_payee_regex) : null

  const [form, setForm] = useState<RuleForm>({
    name: rule?.name ?? '',
    match_text: parsed?.text ?? '',
    match_type: parsed?.matchType ?? 'contains',
    action_category_id: rule?.action_category_id ?? '',
    priority: rule?.priority ?? 10,
  })

  const set = (k: keyof RuleForm, v: string | number | MatchType) =>
    setForm(f => ({ ...f, [k]: v }))

  const grouped = (categories ?? []).reduce<Record<string, typeof categories>>((acc, c) => {
    const g = c?.group_name ?? 'Other'
    acc[g] ??= []
    acc[g]!.push(c)
    return acc
  }, {})

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.match_text.trim()) return
    if (rule) {
      await update.mutateAsync({ id: rule.id, form })
    } else {
      await create.mutateAsync(form)
    }
    onClose()
  }

  const isPending = create.isPending || update.isPending

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-6 w-full max-w-md shadow-xl">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-semibold">{rule ? 'Edit Rule' : 'New Rule'}</h2>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Rule name <span className="text-zinc-600">(optional)</span></label>
            <input
              value={form.name}
              onChange={e => set('name', e.target.value)}
              placeholder="e.g. Amex Payment"
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-2">When payee…</label>
            <div className="flex gap-1 mb-2">
              {(['contains', 'starts_with', 'exact'] as MatchType[]).map(t => (
                <button
                  key={t}
                  type="button"
                  onClick={() => set('match_type', t)}
                  className={`px-3 py-1.5 rounded-md text-xs border transition-colors ${
                    form.match_type === t
                      ? MATCH_COLORS[t]
                      : 'border-zinc-700 text-zinc-400 hover:bg-zinc-800'
                  }`}
                >
                  {MATCH_LABELS[t]}
                </button>
              ))}
            </div>
            <input
              autoFocus={!rule}
              value={form.match_text}
              onChange={e => set('match_text', e.target.value)}
              placeholder={
                form.match_type === 'contains' ? 'e.g. Citi Card Online Payment'
                : form.match_type === 'starts_with' ? 'e.g. Payment To Chase Card'
                : 'e.g. MOBILE PAYMENT - THANK YOU'
              }
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
            <p className="text-xs text-zinc-500 mt-1">
              {form.match_type === 'contains' && 'Matches any payee containing this text.'}
              {form.match_type === 'starts_with' && 'Matches payees that begin with this text.'}
              {form.match_type === 'exact' && 'Only matches this exact payee name.'}
            </p>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Assign to category</label>
            <select
              value={form.action_category_id}
              onChange={e => set('action_category_id', e.target.value)}
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            >
              <option value="">No category change</option>
              {Object.entries(grouped).sort(([a], [b]) => a.localeCompare(b)).map(([group, cats]) => (
                <optgroup key={group} label={group}>
                  {(cats ?? []).map(c => c && (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Priority <span className="text-zinc-600">(higher wins)</span></label>
            <input
              type="number"
              value={form.priority}
              onChange={e => set('priority', Number(e.target.value))}
              className="w-28 bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="flex gap-3 pt-1">
            <button type="button" onClick={onClose} className="flex-1 py-2 rounded-lg border border-zinc-700 text-sm hover:bg-zinc-800 transition-colors">
              Cancel
            </button>
            <button type="submit" disabled={!form.match_text.trim() || isPending} className="flex-1 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50">
              {isPending ? 'Saving…' : rule ? 'Save' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

interface RuleRowProps {
  rule: Rule
  catById: Record<string, { name: string; group_name: string | null }>
}

function RuleRow({ rule, catById }: RuleRowProps) {
  const [editing, setEditing] = useState(false)
  const deleteRule = useDeleteRule()

  const parsed = rule.match_payee_regex ? parseRegex(rule.match_payee_regex) : null
  const cat = rule.action_category_id ? catById[rule.action_category_id] : null

  return (
    <>
      <tr className="border-b border-zinc-800/50 hover:bg-zinc-800/20 transition-colors">
        <td className="px-4 py-3 text-sm font-medium text-zinc-200">
          {rule.name || <span className="text-zinc-500 italic">—</span>}
        </td>
        <td className="px-4 py-3">
          {parsed ? (
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`text-[11px] px-2 py-0.5 rounded border ${MATCH_COLORS[parsed.matchType]}`}>
                {MATCH_LABELS[parsed.matchType]}
              </span>
              <span className="text-sm font-mono text-zinc-200">"{parsed.text}"</span>
            </div>
          ) : (
            <span className="text-zinc-500 text-sm italic">Any transaction</span>
          )}
        </td>
        <td className="px-4 py-3">
          {cat ? (
            <div className="flex items-center gap-1.5 text-sm">
              <ArrowRight size={13} className="text-zinc-500 shrink-0" />
              <span className="text-zinc-400">{cat.group_name ? `${cat.group_name} /` : ''}</span>
              <span className="text-zinc-200">{cat.name}</span>
            </div>
          ) : (
            <span className="text-zinc-500 text-sm italic">No action</span>
          )}
        </td>
        <td className="px-4 py-3 text-sm text-zinc-500 text-center">{rule.priority}</td>
        <td className="px-4 py-3">
          <div className="flex gap-1 justify-end">
            <button
              onClick={() => setEditing(true)}
              className="p-1.5 text-zinc-400 hover:text-white hover:bg-zinc-700 rounded transition-colors"
            >
              <Pencil size={13} />
            </button>
            <button
              onClick={() => { if (confirm('Delete this rule?')) deleteRule.mutate(rule.id) }}
              className="p-1.5 text-zinc-400 hover:text-red-400 hover:bg-zinc-700 rounded transition-colors"
            >
              <Trash2 size={13} />
            </button>
          </div>
        </td>
      </tr>
      {editing && <tr><td colSpan={5}><RuleModal rule={rule} onClose={() => setEditing(false)} /></td></tr>}
    </>
  )
}

export function SettingsPage() {
  const { data: rules, isLoading } = useRules()
  const { data: categories } = useCategories()
  const [showNew, setShowNew] = useState(false)

  const catById = Object.fromEntries(
    (categories ?? []).map(c => [c.id, { name: c.name, group_name: c.group_name }])
  )

  const sorted = [...(rules ?? [])].sort((a, b) => b.priority - a.priority || a.name.localeCompare(b.name))

  return (
    <div className="p-8 max-w-4xl">
      <h1 className="text-2xl font-semibold mb-1">Settings</h1>
      <p className="text-sm text-zinc-400 mb-8">Manage rules and preferences.</p>

      <section>
        <div className="flex items-center justify-between mb-3">
          <div>
            <h2 className="text-base font-semibold">Transaction Rules</h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Rules run on every import and override AI categorization. Higher priority wins.
            </p>
          </div>
          <button
            onClick={() => setShowNew(true)}
            className="flex items-center gap-2 bg-blue-600 hover:bg-blue-500 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <Plus size={15} /> New Rule
          </button>
        </div>

        {isLoading && <div className="text-zinc-400 py-4 text-sm">Loading…</div>}

        {!isLoading && sorted.length === 0 && (
          <div className="border border-zinc-800 rounded-xl px-5 py-10 text-center text-zinc-500 text-sm">
            No rules yet. Create one to auto-categorize future imports.
          </div>
        )}

        {sorted.length > 0 && (
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-zinc-800 text-zinc-400 text-left text-xs">
                  <th className="px-4 py-3 font-medium">Name</th>
                  <th className="px-4 py-3 font-medium">When payee…</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                  <th className="px-4 py-3 font-medium text-center">Priority</th>
                  <th className="px-4 py-3 w-16"></th>
                </tr>
              </thead>
              <tbody>
                {sorted.map(rule => (
                  <RuleRow key={rule.id} rule={rule} catById={catById} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {showNew && <RuleModal onClose={() => setShowNew(false)} />}
    </div>
  )
}
