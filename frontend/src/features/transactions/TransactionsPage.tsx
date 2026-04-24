import { useState } from 'react'
import { Plus, Search, Pencil, Trash2, X, Check, Sparkles, ArrowLeftRight } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import {
  useTransactionsPaged, useCreateTransaction, useUpdateTransaction,
  useDeleteTransaction, useCategorizeTransactions, useDetectTransfers,
  useLinkTransfer, useApplyRules, type TransferProposal, type DetectTransfersResult,
} from './useTransactions'
import { useAccounts } from '@/features/accounts/useAccounts'
import { useCategories } from '@/features/categories/useCategories'
import { ApiError } from '@/lib/api'
import { transactionSchema, type TransactionForm } from '@/lib/schemas'
import type { Transaction } from '@/lib/types'

const SOURCE_BADGE: Record<string, { label: string; cls: string }> = {
  rule:    { label: 'Rule',    cls: 'border-blue-500/30 bg-blue-500/10 text-blue-300' },
  history: { label: 'Pattern', cls: 'border-purple-500/30 bg-purple-500/10 text-purple-300' },
  ai:      { label: 'AI',      cls: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' },
  ai_web:  { label: 'AI+Web',  cls: 'border-teal-500/30 bg-teal-500/10 text-teal-300' },
  manual:  { label: 'Manual',  cls: 'border-zinc-600/50 bg-zinc-800 text-zinc-400' },
}

function SourceBadge({ source }: { source: string }) {
  const s = SOURCE_BADGE[source]
  if (!s) return null
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded border ${s.cls}`}>{s.label}</span>
  )
}

interface TransferReviewModalProps {
  result: DetectTransfersResult
  accountsById: Record<string, { name: string }>
  onClose: () => void
}

function TransferReviewModal({ result, accountsById, onClose }: TransferReviewModalProps) {
  const link = useLinkTransfer()
  const [dismissed, setDismissed] = useState<Set<number>>(new Set())
  const [linked, setLinked] = useState<Set<number>>(new Set())

  const handleLink = async (idx: number, p: TransferProposal) => {
    await link.mutateAsync({ tx_id: p.tx1_id, paired_tx_id: p.tx2_id })
    setLinked(prev => new Set(prev).add(idx))
  }

  const fmt = (n: string) =>
    new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(parseFloat(n))

  const active = result.proposals.filter((_, i) => !dismissed.has(i) && !linked.has(i))

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl w-full max-w-2xl shadow-xl flex flex-col max-h-[85vh]">
        <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-700">
          <div>
            <h2 className="text-lg font-semibold">Transfer Detection</h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              {result.auto_linked} pair{result.auto_linked !== 1 ? 's' : ''} auto-linked.
              {active.length > 0 ? ` Review ${active.length} proposed match${active.length !== 1 ? 'es' : ''}.` : ''}
            </p>
          </div>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>
        <div className="overflow-y-auto flex-1 px-6 py-4">
          {active.length === 0 ? (
            <div className="text-center py-8 text-zinc-500 text-sm">
              {result.proposals.length === 0 ? 'No proposed matches to review.' : 'All proposals resolved.'}
            </div>
          ) : (
            <div className="space-y-3">
              {result.proposals.map((p, i) => {
                if (dismissed.has(i) || linked.has(i)) return null
                return (
                  <div key={i} className="bg-zinc-800/50 border border-zinc-700 rounded-lg p-4">
                    <div className="flex items-center justify-between mb-3">
                      <span className="text-sm font-medium text-zinc-200">{fmt(p.amount)}</span>
                      <span className="text-xs text-zinc-500">{p.date_diff_days}d apart</span>
                    </div>
                    <div className="grid grid-cols-2 gap-3 mb-3 text-sm">
                      <div className="bg-zinc-900 rounded p-2">
                        <div className="text-xs text-zinc-500 mb-1">{accountsById[p.tx1_account_id]?.name ?? 'Unknown'}</div>
                        <div className="text-zinc-200">{p.tx1_payee || '—'}</div>
                        <div className="text-xs text-zinc-400 mt-1">{p.tx1_date}</div>
                      </div>
                      <div className="bg-zinc-900 rounded p-2">
                        <div className="text-xs text-zinc-500 mb-1">{accountsById[p.tx2_account_id]?.name ?? 'Unknown'}</div>
                        <div className="text-zinc-200">{p.tx2_payee || '—'}</div>
                        <div className="text-xs text-zinc-400 mt-1">{p.tx2_date}</div>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={() => handleLink(i, p)}
                        disabled={link.isPending}
                        className="flex-1 py-1.5 text-xs bg-blue-600 hover:bg-blue-500 rounded-lg font-medium transition-colors disabled:opacity-50"
                      >
                        Link as transfer
                      </button>
                      <button
                        onClick={() => setDismissed(prev => new Set(prev).add(i))}
                        className="px-3 py-1.5 text-xs text-zinc-400 hover:text-white border border-zinc-700 rounded-lg transition-colors"
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
        <div className="px-6 py-4 border-t border-zinc-700 flex justify-end">
          <button onClick={onClose} className="px-4 py-2 text-sm border border-zinc-700 rounded-lg hover:bg-zinc-800 transition-colors">Close</button>
        </div>
      </div>
    </div>
  )
}

const LIABILITY_TYPES = new Set(['credit_card', 'loan', 'mortgage'])
const LIABILITY_CREDIT_HINTS = ['payment', 'autopay', 'refund', 'credit', 'reward']

const ACCOUNT_TYPE_LABELS: Record<string, string> = {
  checking: 'Checking', savings: 'Savings', credit_card: 'Credit Card',
  loan: 'Loan', mortgage: 'Mortgage', investment: 'Investment', cash: 'Cash', other: 'Other',
}

function isLiability(type?: string) {
  return type ? LIABILITY_TYPES.has(type) : false
}

function formatAccountLabel(account: { name: string; type: string }) {
  const typeLabel = ACCOUNT_TYPE_LABELS[account.type] ?? account.type
  return isLiability(account.type) ? `${account.name} (${typeLabel} liability)` : `${account.name} (${typeLabel})`
}

function transactionEffectiveAmount(
  tx: { amount: string; payee: string; memo: string; account_id: string },
  accountsById: Record<string, { type: string }>,
) {
  const amount = parseFloat(tx.amount)
  const account = accountsById[tx.account_id]
  if (!account || !isLiability(account.type) || amount <= 0) return amount

  const text = `${tx.payee} ${tx.memo}`.toLowerCase()
  const looksLikeCredit = LIABILITY_CREDIT_HINTS.some(fragment => text.includes(fragment))
  return looksLikeCredit ? amount : -amount
}

function formatAmount(amount: number) {
  return (amount < 0 ? '-' : '+') + new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Math.abs(amount))
}

interface TxModalProps {
  tx?: Transaction
  onClose: () => void
}

function TxModal({ tx, onClose }: TxModalProps) {
  const { data: accounts } = useAccounts()
  const { data: categories } = useCategories()
  const create = useCreateTransaction()
  const update = useUpdateTransaction()

  const { register, handleSubmit, formState: { errors } } = useForm<TransactionForm>({
    resolver: zodResolver(transactionSchema),
    defaultValues: tx
      ? { account_id: tx.account_id, date: tx.date, amount: tx.amount, payee: tx.payee, memo: tx.memo, category_id: tx.category_id ?? undefined, cleared: tx.cleared }
      : { date: new Date().toISOString().slice(0, 10), cleared: false },
  })

  const onSubmit = async (data: TransactionForm) => {
    if (tx) {
      await update.mutateAsync({ id: tx.id, ...data })
    } else {
      await create.mutateAsync(data as Parameters<typeof create.mutateAsync>[0])
    }
    onClose()
  }

  const grouped = (categories ?? []).reduce<Record<string, typeof categories>>((acc, c) => {
    const g = c?.group_name ?? 'Other'
    acc[g] ??= []
    acc[g]!.push(c)
    return acc
  }, {})

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-6 w-full max-w-md shadow-xl">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-semibold">{tx ? 'Edit Transaction' : 'New Transaction'}</h2>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Date</label>
              <input type="date" {...register('date')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Amount</label>
              <input {...register('amount')} placeholder="-42.00" className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
              {errors.amount && <p className="text-red-400 text-xs mt-1">{errors.amount.message}</p>}
            </div>
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Account</label>
            <select {...register('account_id')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500">
              <option value="">Select account…</option>
              {(accounts ?? []).map(a => <option key={a.id} value={a.id}>{formatAccountLabel(a)}</option>)}
            </select>
            {errors.account_id && <p className="text-red-400 text-xs mt-1">Account is required</p>}
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Payee</label>
            <input {...register('payee')} placeholder="e.g. Starbucks" className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Category</label>
            <select {...register('category_id')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500">
              <option value="">Uncategorized</option>
              {Object.entries(grouped).map(([group, cats]) => (
                <optgroup key={group} label={group}>
                  {(cats ?? []).map(c => c && <option key={c.id} value={c.id}>{c.name}</option>)}
                </optgroup>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Memo</label>
            <input {...register('memo')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
          </div>
          <div className="flex items-center gap-2">
            <input type="checkbox" {...register('cleared')} id="cleared" className="accent-blue-500" />
            <label htmlFor="cleared" className="text-sm text-zinc-300">Cleared</label>
          </div>
          <div className="flex gap-3 pt-1">
            <button type="button" onClick={onClose} className="flex-1 py-2 rounded-lg border border-zinc-700 text-sm hover:bg-zinc-800 transition-colors">Cancel</button>
            <button type="submit" disabled={create.isPending || update.isPending} className="flex-1 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50">
              {tx ? 'Save' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function TransactionsPage() {
  const [search, setSearch] = useState('')
  const [accountFilter, setAccountFilter] = useState('')
  const [modal, setModal] = useState<{ open: boolean; tx?: Transaction }>({ open: false })
  const [categorizeMessage, setCategorizeMessage] = useState<string | null>(null)
  const [transferResult, setTransferResult] = useState<DetectTransfersResult | null>(null)

  const { data: accounts } = useAccounts()
  const { data: categories } = useCategories()
  const {
    data: txPages,
    isLoading,
    error,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useTransactionsPaged({
    search: search || undefined,
    account_id: accountFilter || undefined,
  })
  const transactions = txPages?.pages.flat() ?? []
  const deleteTx = useDeleteTransaction()
  const categorizeTx = useCategorizeTransactions()
  const detectTransfers = useDetectTransfers()
  const applyRules = useApplyRules()

  const catById = Object.fromEntries((categories ?? []).map(c => [c.id, c]))
  const acctById = Object.fromEntries((accounts ?? []).map(a => [a.id, a]))
  const uncategorizedVisible = (transactions ?? []).filter(tx => !tx.category_id)

  const runCategorization = async (useWebSearch = false) => {
    if (!uncategorizedVisible.length) return
    setCategorizeMessage(null)
    try {
      const result = await categorizeTx.mutateAsync({
        transaction_ids: uncategorizedVisible.map(tx => tx.id),
        use_web_search: useWebSearch,
      })
      const message = [
        `${result.updated} categorized`,
        result.skipped ? `${result.skipped} skipped` : null,
        result.errors.length ? `${result.errors.length} model issue${result.errors.length === 1 ? '' : 's'}` : null,
      ].filter(Boolean).join(' • ')
      setCategorizeMessage(message || 'No changes made')
    } catch (error) {
      setCategorizeMessage(error instanceof ApiError ? error.detail : 'Categorization failed')
    }
  }

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Transactions</h1>
          <p className="text-sm text-zinc-400 mt-1">Liability accounts are marked in red. Ollama categorization stays local.</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => runCategorization(true)}
            disabled={categorizeTx.isPending || !uncategorizedVisible.length}
            className="flex items-center gap-2 border border-emerald-600/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20 px-3 py-2 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 disabled:hover:bg-emerald-500/10"
          >
            <Sparkles size={16} />
            {categorizeTx.isPending ? 'Categorizing…' : `Categorize ${uncategorizedVisible.length || ''}`.trim()}
          </button>
          <button
            onClick={async () => {
              const result = await detectTransfers.mutateAsync()
              setTransferResult(result)
            }}
            disabled={detectTransfers.isPending}
            className="flex items-center gap-2 border border-blue-600/40 bg-blue-500/10 text-blue-200 hover:bg-blue-500/20 px-3 py-2 rounded-lg text-sm font-medium transition-colors disabled:opacity-50"
          >
            <ArrowLeftRight size={15} />
            {detectTransfers.isPending ? 'Detecting…' : 'Detect Transfers'}
          </button>
          <button
            onClick={async () => {
              const r = await applyRules.mutateAsync()
              setCategorizeMessage(`Rules applied: ${r.updated_payee} payees updated, ${r.updated_category} categories updated`)
            }}
            disabled={applyRules.isPending}
            className="flex items-center gap-2 border border-zinc-600/60 bg-zinc-800/60 text-zinc-300 hover:bg-zinc-700/60 px-3 py-2 rounded-lg text-sm font-medium transition-colors disabled:opacity-50"
          >
            {applyRules.isPending ? 'Applying…' : 'Apply Rules'}
          </button>
          <button
            onClick={() => setModal({ open: true })}
            className="flex items-center gap-2 bg-blue-600 hover:bg-blue-500 px-3 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <Plus size={16} /> New
          </button>
        </div>
      </div>

      {categorizeMessage && (
        <div className="mb-4 rounded-lg border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100">
          {categorizeMessage}
        </div>
      )}

      <div className="flex gap-3 mb-5">
        <div className="relative flex-1 max-w-xs">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search payee or memo…"
            className="w-full bg-zinc-900 border border-zinc-700 rounded-lg pl-8 pr-3 py-2 text-sm focus:outline-none focus:border-blue-500"
          />
        </div>
        <select
          value={accountFilter}
          onChange={e => setAccountFilter(e.target.value)}
          className="bg-zinc-900 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
        >
          <option value="">All accounts</option>
          {(accounts ?? []).map(a => <option key={a.id} value={a.id}>{formatAccountLabel(a)}</option>)}
        </select>
      </div>

      {isLoading ? (
        <div className="text-zinc-400 py-8">Loading…</div>
      ) : error ? (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-sm text-red-400">
          Could not load transactions right now.
        </div>
      ) : !transactions?.length ? (
        <div className="text-center py-16 text-zinc-500">
          <p className="text-lg">No transactions yet.</p>
          <p className="text-sm mt-1">Add your first transaction or import a CSV.</p>
        </div>
      ) : (
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-zinc-800 text-zinc-400 text-left">
                <th className="px-4 py-3 font-medium">Date</th>
                <th className="px-4 py-3 font-medium">Payee</th>
                <th className="px-4 py-3 font-medium">Account</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium text-right">Amount</th>
                <th className="px-4 py-3 font-medium w-16">C</th>
                <th className="px-4 py-3 w-20"></th>
              </tr>
            </thead>
            <tbody>
              {transactions.map((tx) => {
                const cat = tx.category_id ? catById[tx.category_id] : null
                const acct = acctById[tx.account_id]
                const displayAmount = transactionEffectiveAmount(tx, acctById)
                return (
                  <tr key={tx.id} className="border-b border-zinc-800/50 hover:bg-zinc-800/30 transition-colors">
                    <td className="px-4 py-3 text-zinc-400">{tx.date}</td>
                    <td className="px-4 py-3 font-medium">{tx.payee || <span className="text-zinc-500 italic">—</span>}</td>
                    <td className="px-4 py-3">
                      {acct ? (
                        <div className="flex items-center gap-2">
                          <span className={isLiability(acct.type) ? 'text-red-300' : 'text-zinc-400'}>{acct.name}</span>
                          <span
                            className={`text-[11px] px-2 py-0.5 rounded-full border ${
                              isLiability(acct.type)
                                ? 'border-red-500/30 bg-red-500/10 text-red-300'
                                : 'border-zinc-700 bg-zinc-800 text-zinc-400'
                            }`}
                          >
                            {ACCOUNT_TYPE_LABELS[acct.type] ?? acct.type}
                          </span>
                        </div>
                      ) : (
                        <span className="text-zinc-500">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {cat ? (
                        <div className="flex items-center gap-1.5">
                          <span className="text-xs bg-zinc-800 px-2 py-0.5 rounded-full text-zinc-300">{cat.name}</span>
                          {tx.category_source && <SourceBadge source={tx.category_source} />}
                        </div>
                      ) : (
                        <span className="text-zinc-600 text-xs">Uncategorized</span>
                      )}
                    </td>
                    <td className={`px-4 py-3 text-right font-mono font-medium ${displayAmount < 0 ? 'text-red-400' : 'text-green-400'}`}>
                      {formatAmount(displayAmount)}
                    </td>
                    <td className="px-4 py-3">
                      {tx.cleared && <Check size={14} className="text-green-400" />}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1">
                        <button onClick={() => setModal({ open: true, tx })} className="p-1.5 text-zinc-400 hover:text-white hover:bg-zinc-700 rounded transition-colors">
                          <Pencil size={13} />
                        </button>
                        <button
                          onClick={() => { if (confirm('Delete this transaction?')) deleteTx.mutate(tx.id) }}
                          className="p-1.5 text-zinc-400 hover:text-red-400 hover:bg-zinc-700 rounded transition-colors"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {hasNextPage && (
        <div className="mt-4 flex justify-center">
          <button
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
            className="px-5 py-2 text-sm border border-zinc-700 rounded-lg hover:bg-zinc-800 transition-colors disabled:opacity-50"
          >
            {isFetchingNextPage ? 'Loading…' : 'Load more'}
          </button>
        </div>
      )}

      {modal.open && <TxModal tx={modal.tx} onClose={() => setModal({ open: false })} />}
      {transferResult && (
        <TransferReviewModal
          result={transferResult}
          accountsById={acctById}
          onClose={() => setTransferResult(null)}
        />
      )}
    </div>
  )
}
