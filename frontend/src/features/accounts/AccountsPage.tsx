import { useState } from 'react'
import { Plus, Pencil, Trash2, X, CheckCircle2, Circle, CheckCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useAccounts, useCreateAccount, useUpdateAccount, useDeleteAccount, useReconcileAccount } from './useAccounts'
import { useTransactions } from '@/features/transactions/useTransactions'
import { accountSchema, type AccountForm } from '@/lib/schemas'
import type { Account } from '@/lib/types'

const ACCOUNT_TYPE_LABELS: Record<string, string> = {
  checking: 'Checking',
  savings: 'Savings',
  credit_card: 'Credit Card',
  loan: 'Loan',
  mortgage: 'Mortgage',
  investment: 'Investment',
  cash: 'Cash',
  other: 'Other',
}

const LIABILITY_TYPES = new Set(['credit_card', 'loan', 'mortgage'])

function isLiability(type: string) { return LIABILITY_TYPES.has(type) }

function effectiveBalance(account: Account) {
  const b = parseFloat(account.balance)
  return isLiability(account.type) ? -Math.abs(b) : b
}

function formatBalance(account: Account) {
  const b = effectiveBalance(account)
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: account.currency }).format(Math.abs(b))
}

function balanceColor(account: Account) {
  const b = effectiveBalance(account)
  if (b === 0) return 'text-zinc-400'
  return b < 0 ? 'text-red-400' : 'text-green-400'
}

function fmtDate(iso: string) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// ── Reconcile modal ───────────────────────────────────────────────────────────

interface ReconcileModalProps {
  account: Account
  onClose: () => void
}

function ReconcileModal({ account, onClose }: ReconcileModalProps) {
  const { data: allTxs } = useTransactions({ account_id: account.id, limit: 200 })
  const reconcile = useReconcileAccount()

  const unreconciled = (allTxs ?? []).filter(tx => !tx.reconciled)
  const [statementBalance, setStatementBalance] = useState('')
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [done, setDone] = useState(false)

  const toggle = (id: string) =>
    setChecked(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })

  const checkedTxs = unreconciled.filter(tx => checked.has(tx.id))
  const clearedSum = checkedTxs.reduce((s, tx) => {
    const amt = parseFloat(tx.amount)
    return s + (isLiability(account.type) && amt > 0 ? -amt : amt)
  }, 0)

  const stmtNum = parseFloat(statementBalance)
  const diff = isNaN(stmtNum) ? null : clearedSum - stmtNum
  const balanced = diff !== null && Math.abs(diff) < 0.005
  const fmt = (n: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: account.currency }).format(n)

  const handleFinish = async () => {
    if (!balanced || checked.size === 0) return
    await reconcile.mutateAsync({
      id: account.id,
      statement_balance: statementBalance,
      transaction_ids: Array.from(checked),
    })
    setDone(true)
  }

  if (done) {
    return (
      <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
        <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-8 w-full max-w-sm text-center shadow-xl">
          <CheckCircle2 size={40} className="text-emerald-400 mx-auto mb-4" />
          <p className="text-lg font-semibold mb-1">Reconciled!</p>
          <p className="text-sm text-zinc-400 mb-6">{checked.size} transactions marked as reconciled.</p>
          <button onClick={onClose} className="w-full py-2 bg-emerald-600 hover:bg-emerald-500 rounded-lg text-sm font-medium transition-colors">Done</button>
        </div>
      </div>
    )
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl w-full max-w-2xl shadow-xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-700">
          <div>
            <h2 className="text-lg font-semibold">Reconcile — {account.name}</h2>
            <p className="text-xs text-zinc-400 mt-0.5">Check off transactions that appear on your statement, then enter the statement balance.</p>
          </div>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>

        {/* Statement balance input */}
        <div className="px-6 py-4 border-b border-zinc-700 flex items-center gap-4">
          <label className="text-sm text-zinc-400 shrink-0">Statement balance</label>
          <input
            type="number"
            step="0.01"
            placeholder="0.00"
            value={statementBalance}
            onChange={e => setStatementBalance(e.target.value)}
            className="flex-1 bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
          />
          <div className="text-right shrink-0">
            <div className="text-xs text-zinc-400">Cleared sum</div>
            <div className="text-sm font-mono font-medium">{fmt(clearedSum)}</div>
          </div>
          {diff !== null && (
            <div className={`text-right shrink-0 px-3 py-1.5 rounded-lg border ${balanced ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400' : 'border-amber-500/30 bg-amber-500/10 text-amber-400'}`}>
              <div className="text-xs">{balanced ? '✓ Balanced' : 'Difference'}</div>
              {!balanced && <div className="text-sm font-mono font-medium">{fmt(diff)}</div>}
            </div>
          )}
        </div>

        {/* Transaction list */}
        <div className="overflow-y-auto flex-1">
          {unreconciled.length === 0 ? (
            <div className="text-center py-12 text-zinc-500 text-sm">All transactions are already reconciled.</div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-zinc-800 text-zinc-400 text-left text-xs">
                  <th className="px-4 py-2 w-8"></th>
                  <th className="px-4 py-2">Date</th>
                  <th className="px-4 py-2">Payee</th>
                  <th className="px-4 py-2 text-right">Amount</th>
                  <th className="px-4 py-2 w-16">Cleared</th>
                </tr>
              </thead>
              <tbody>
                {unreconciled.map(tx => {
                  const isChecked = checked.has(tx.id)
                  const amt = parseFloat(tx.amount)
                  const display = isLiability(account.type) && amt > 0 ? -amt : amt
                  return (
                    <tr
                      key={tx.id}
                      onClick={() => toggle(tx.id)}
                      className={`border-b border-zinc-800/50 cursor-pointer transition-colors ${isChecked ? 'bg-emerald-500/5' : 'hover:bg-zinc-800/30'}`}
                    >
                      <td className="px-4 py-2.5">
                        {isChecked
                          ? <CheckCircle2 size={16} className="text-emerald-400" />
                          : <Circle size={16} className="text-zinc-600" />}
                      </td>
                      <td className="px-4 py-2.5 text-zinc-400">{tx.date}</td>
                      <td className="px-4 py-2.5">{tx.payee || <span className="text-zinc-500 italic">—</span>}</td>
                      <td className={`px-4 py-2.5 text-right font-mono ${display < 0 ? 'text-red-400' : 'text-green-400'}`}>
                        {display < 0 ? '-' : '+'}{new Intl.NumberFormat('en-US', { style: 'currency', currency: account.currency }).format(Math.abs(display))}
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        {tx.cleared && <span className="text-xs text-emerald-400">✓</span>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-zinc-700 flex items-center justify-between">
          <span className="text-sm text-zinc-400">{checked.size} of {unreconciled.length} selected</span>
          <div className="flex gap-3">
            <button onClick={onClose} className="px-4 py-2 text-sm border border-zinc-700 rounded-lg hover:bg-zinc-800 transition-colors">Cancel</button>
            <button
              onClick={handleFinish}
              disabled={!balanced || checked.size === 0 || reconcile.isPending}
              className="px-4 py-2 text-sm bg-emerald-600 hover:bg-emerald-500 rounded-lg font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {reconcile.isPending ? 'Saving…' : 'Finish Reconciliation'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Account form modal ────────────────────────────────────────────────────────

interface AccountFormModalProps {
  account?: Account
  onClose: () => void
}

function AccountFormModal({ account, onClose }: AccountFormModalProps) {
  const create = useCreateAccount()
  const update = useUpdateAccount()
  const [submitError, setSubmitError] = useState<string | null>(null)
  const { register, handleSubmit, formState: { errors } } = useForm<AccountForm>({
    resolver: zodResolver(accountSchema),
    defaultValues: account
      ? { name: account.name, type: account.type as AccountForm['type'], currency: account.currency, institution: account.institution ?? '', include_in_net_worth: account.include_in_net_worth }
      : { type: 'checking' as AccountForm['type'], currency: 'USD', include_in_net_worth: true },
  })

  const onSubmit = async (data: AccountForm) => {
    setSubmitError(null)
    try {
      if (account) {
        await update.mutateAsync({ id: account.id, ...data })
      } else {
        await create.mutateAsync(data as Parameters<typeof create.mutateAsync>[0])
      }
      onClose()
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : 'Something went wrong')
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-6 w-full max-w-md shadow-xl">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-semibold">{account ? 'Edit Account' : 'New Account'}</h2>
          <button onClick={onClose} className="text-zinc-400 hover:text-white"><X size={18} /></button>
        </div>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label className="block text-sm text-zinc-400 mb-1">Name</label>
            <input {...register('name')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
            {errors.name && <p className="text-red-400 text-xs mt-1">{errors.name.message}</p>}
          </div>
          <div>
            <label className="block text-sm text-zinc-400 mb-1">Type</label>
            <select {...register('type')} className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500">
              {Object.entries(ACCOUNT_TYPE_LABELS).map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm text-zinc-400 mb-1">Institution</label>
            <input {...register('institution')} placeholder="e.g. Chase, Fidelity" className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
          </div>
          <div className="flex items-center gap-2">
            <input type="checkbox" {...register('include_in_net_worth')} id="networth" className="accent-blue-500" />
            <label htmlFor="networth" className="text-sm text-zinc-300">Include in net worth</label>
          </div>
          {submitError && <p className="text-red-400 text-sm">{submitError}</p>}
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 py-2 rounded-lg border border-zinc-700 text-sm hover:bg-zinc-800 transition-colors">Cancel</button>
            <button type="submit" disabled={create.isPending || update.isPending} className="flex-1 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50">
              {account ? 'Save' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────

export function AccountsPage() {
  const { data: accounts, isLoading } = useAccounts()
  const deleteAccount = useDeleteAccount()
  const [modal, setModal] = useState<{ open: boolean; account?: Account }>({ open: false })
  const [reconciling, setReconciling] = useState<Account | null>(null)

  if (isLoading) return <div className="p-8 text-zinc-400">Loading accounts…</div>

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold">Accounts</h1>
        <button
          onClick={() => setModal({ open: true })}
          className="flex items-center gap-2 bg-blue-600 hover:bg-blue-500 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
        >
          <Plus size={16} /> New Account
        </button>
      </div>

      {(!accounts || accounts.length === 0) ? (
        <div className="text-center py-16 text-zinc-500">
          <p className="text-lg">No accounts yet.</p>
          <p className="text-sm mt-1">Add your first account to get started.</p>
        </div>
      ) : (
        <div className="space-y-2">
          {accounts.map((acct) => (
            <div key={acct.id} className="bg-zinc-900 border border-zinc-800 rounded-xl px-5 py-4 flex items-center gap-4">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{acct.name}</span>
                  <span className="text-xs text-zinc-500 bg-zinc-800 px-2 py-0.5 rounded-full">
                    {ACCOUNT_TYPE_LABELS[acct.type] ?? acct.type}
                  </span>
                  {acct.institution && <span className="text-xs text-zinc-500">{acct.institution}</span>}
                </div>
                {acct.last_reconciled_at && (
                  <div className="flex items-center gap-1.5 mt-1">
                    <CheckCheck size={11} className="text-emerald-500" />
                    <span className="text-xs text-zinc-500">
                      Reconciled {fmtDate(acct.last_reconciled_at.slice(0, 10))}
                      {acct.last_reconciled_balance && ` · ${new Intl.NumberFormat('en-US', { style: 'currency', currency: acct.currency }).format(parseFloat(acct.last_reconciled_balance))}`}
                    </span>
                  </div>
                )}
              </div>
              <span className={`font-mono text-sm font-medium ${balanceColor(acct)}`}>
                {effectiveBalance(acct) < 0 ? '-' : ''}{formatBalance(acct)}
              </span>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setReconciling(acct)}
                  className="px-3 py-1.5 text-xs text-zinc-400 hover:text-white border border-zinc-700 hover:border-zinc-500 rounded-lg transition-colors"
                  title="Reconcile account"
                >
                  Reconcile
                </button>
                <button
                  onClick={() => setModal({ open: true, account: acct })}
                  className="p-2 text-zinc-400 hover:text-white hover:bg-zinc-800 rounded-lg transition-colors"
                >
                  <Pencil size={14} />
                </button>
                <button
                  onClick={() => {
                    if (confirm(`Delete account "${acct.name}"?`)) deleteAccount.mutate(acct.id)
                  }}
                  className="p-2 text-zinc-400 hover:text-red-400 hover:bg-zinc-800 rounded-lg transition-colors"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {modal.open && (
        <AccountFormModal account={modal.account} onClose={() => setModal({ open: false })} />
      )}
      {reconciling && (
        <ReconcileModal account={reconciling} onClose={() => setReconciling(null)} />
      )}
    </div>
  )
}
