import { useState } from 'react'
import { CalendarClock, TrendingUp, ChevronDown, ChevronRight, X, RotateCcw } from 'lucide-react'
import {
  useSubscriptions,
  useForecast,
  useDismissedSubscriptions,
  useDismissSubscription,
  useUndismissSubscription,
} from './useSubscriptions'
import { useAccounts } from '@/features/accounts/useAccounts'
import { useCategories } from '@/features/categories/useCategories'
import type { Subscription } from '@/lib/types'

const FREQ_LABEL: Record<string, string> = {
  weekly: 'Weekly',
  biweekly: 'Bi-weekly',
  monthly: 'Monthly',
  quarterly: 'Quarterly',
}

const FREQ_COLOR: Record<string, string> = {
  weekly: 'bg-blue-900/40 text-blue-300',
  biweekly: 'bg-purple-900/40 text-purple-300',
  monthly: 'bg-green-900/40 text-green-300',
  quarterly: 'bg-amber-900/40 text-amber-300',
}

function fmt(amount: string) {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(
    parseFloat(amount),
  )
}

function fmtSigned(amount: string) {
  const n = parseFloat(amount)
  const abs = Math.abs(n)
  const s = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(abs)
  return n >= 0 ? `+${s}` : `-${s}`
}

function daysUntil(dateStr: string) {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const d = new Date(dateStr + 'T00:00:00')
  return Math.round((d.getTime() - today.getTime()) / 86400000)
}

type Tab = 'subscriptions' | 'income' | 'forecast' | 'dismissed'

interface SubscriptionRowProps {
  sub: Subscription
  accountName: (id: string) => string
  catName: (id: string | null) => string
  isIncome: boolean
  onDismiss: (payee: string) => void
  dismissing: boolean
}

function SubscriptionRow({ sub, accountName, catName, isIncome, onDismiss, dismissing }: SubscriptionRowProps) {
  const [expanded, setExpanded] = useState(false)
  const days = daysUntil(sub.next_expected)
  const soon = !isIncome && days <= 7

  return (
    <>
      <tr
        className="border-b border-zinc-800/50 hover:bg-zinc-800/20 cursor-pointer"
        onClick={() => setExpanded((v) => !v)}
      >
        <td className="px-4 py-3">
          <div className="flex items-center gap-2">
            {expanded ? (
              <ChevronDown size={14} className="text-zinc-500 shrink-0" />
            ) : (
              <ChevronRight size={14} className="text-zinc-500 shrink-0" />
            )}
            <span className="text-white font-medium">{sub.payee}</span>
            <span className="text-zinc-600 text-xs">×{sub.occurrence_count}</span>
          </div>
        </td>
        <td className="px-4 py-3">
          <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${FREQ_COLOR[sub.frequency]}`}>
            {FREQ_LABEL[sub.frequency]}
          </span>
        </td>
        <td className={`px-4 py-3 text-right tabular-nums font-medium ${isIncome ? 'text-green-400' : 'text-white'}`}>
          {isIncome ? '+' : ''}{fmt(sub.avg_amount)}
        </td>
        <td className="px-4 py-3 text-right text-zinc-300 tabular-nums">
          {isIncome ? '+' : ''}{fmt(sub.monthly_equivalent)}
        </td>
        <td className="px-4 py-3">
          <span className={`text-xs ${soon ? 'text-amber-400 font-medium' : 'text-zinc-400'}`}>
            {sub.next_expected}
            {soon && ` (${days === 0 ? 'today' : `${days}d`})`}
          </span>
        </td>
        <td className="px-4 py-3 text-zinc-400 text-xs">{accountName(sub.account_id)}</td>
        <td className="px-4 py-3 text-zinc-400 text-xs">{catName(sub.category_id)}</td>
        <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
          <button
            title="Remove from list"
            disabled={dismissing}
            onClick={() => onDismiss(sub.payee)}
            className="p-1 rounded text-zinc-600 hover:text-red-400 hover:bg-zinc-800 transition-colors disabled:opacity-40"
          >
            <X size={14} />
          </button>
        </td>
      </tr>
      {expanded && (
        <tr className="border-b border-zinc-800/50 bg-zinc-950/60">
          <td colSpan={8} className="px-8 py-3">
            <p className="text-xs text-zinc-500 mb-2 font-medium uppercase tracking-wide">
              Matched transactions
            </p>
            <div className="space-y-1">
              {sub.matched_transactions.map((tx) => (
                <div key={tx.id} className="flex items-center gap-6 text-xs">
                  <span className="text-zinc-500 w-24 shrink-0">{tx.date}</span>
                  <span className={`tabular-nums ${parseFloat(tx.amount) < 0 ? 'text-red-400' : 'text-green-400'}`}>
                    {fmtSigned(tx.amount)}
                  </span>
                </div>
              ))}
            </div>
            <p className="text-xs text-zinc-600 mt-3">
              Click the × to hide this payee from subscriptions if it was a one-time purchase.
            </p>
          </td>
        </tr>
      )}
    </>
  )
}

function SubTable({
  subs,
  accountName,
  catName,
  isIncome,
  onDismiss,
  dismissingPayee,
}: {
  subs: Subscription[]
  accountName: (id: string) => string
  catName: (id: string | null) => string
  isIncome: boolean
  onDismiss: (payee: string) => void
  dismissingPayee: string | null
}) {
  return (
    <div className="rounded-xl border border-zinc-800 overflow-hidden">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-zinc-800 bg-zinc-900/60">
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">
              {isIncome ? 'Source' : 'Payee'}
            </th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Frequency</th>
            <th className="px-4 py-3 text-right text-zinc-400 font-medium">Amount</th>
            <th className="px-4 py-3 text-right text-zinc-400 font-medium">Monthly equiv.</th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">
              {isIncome ? 'Next expected' : 'Next due'}
            </th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Account</th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Category</th>
            <th className="px-4 py-3 w-8" />
          </tr>
        </thead>
        <tbody>
          {subs.map((sub) => (
            <SubscriptionRow
              key={`${sub.payee}-${sub.frequency}`}
              sub={sub}
              accountName={accountName}
              catName={catName}
              isIncome={isIncome}
              onDismiss={onDismiss}
              dismissing={dismissingPayee === sub.payee}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SubscriptionsPage() {
  const [tab, setTab] = useState<Tab>('subscriptions')
  const [forecastDays, setForecastDays] = useState(60)
  const [dismissingPayee, setDismissingPayee] = useState<string | null>(null)

  const { data: subs = [], isLoading: subsLoading } = useSubscriptions(180, 'expense')
  const { data: income = [], isLoading: incomeLoading } = useSubscriptions(180, 'income')
  const { data: forecast = [], isLoading: forecastLoading } = useForecast(forecastDays)
  const { data: dismissed = [], isLoading: dismissedLoading } = useDismissedSubscriptions()
  const { data: accounts = [] } = useAccounts()
  const { data: categories = [] } = useCategories()

  const dismissMutation = useDismissSubscription()
  const undismissMutation = useUndismissSubscription()

  const accountName = (id: string) => accounts.find((a) => a.id === id)?.name ?? id.slice(0, 8)
  const catName = (id: string | null) =>
    id ? (categories.find((c) => c.id === id)?.name ?? '—') : '—'

  const totalMonthly = subs.reduce((sum, s) => sum + parseFloat(s.monthly_equivalent), 0).toFixed(2)

  function handleDismiss(payee: string) {
    setDismissingPayee(payee)
    dismissMutation.mutate(payee, { onSettled: () => setDismissingPayee(null) })
  }

  const TABS: [Tab, string][] = [
    ['subscriptions', 'Bills & Subscriptions'],
    ['income', 'Recurring Income'],
    ['forecast', 'Upcoming'],
    ['dismissed', `Hidden (${dismissed.length})`],
  ]

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Subscriptions</h1>
          <p className="text-zinc-400 text-sm mt-1">
            Recurring bills detected from your transaction history
          </p>
        </div>
        {tab === 'subscriptions' && subs.length > 0 && (
          <div className="text-right">
            <p className="text-zinc-400 text-xs">Est. monthly cost</p>
            <p className="text-2xl font-semibold text-white">{fmt(totalMonthly)}</p>
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-zinc-800/50 rounded-lg p-1 w-fit flex-wrap">
        {TABS.map(([t, label]) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${
              tab === t ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-white'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Bills tab */}
      {tab === 'subscriptions' && (
        <>
          {subsLoading ? (
            <p className="text-zinc-400 text-sm">Analysing transactions…</p>
          ) : subs.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
              <CalendarClock size={32} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">
                No recurring bills detected. Import at least 2 months of transactions to enable detection.
              </p>
            </div>
          ) : (
            <SubTable
              subs={subs}
              accountName={accountName}
              catName={catName}
              isIncome={false}
              onDismiss={handleDismiss}
              dismissingPayee={dismissingPayee}
            />
          )}
        </>
      )}

      {/* Income tab */}
      {tab === 'income' && (
        <>
          {incomeLoading ? (
            <p className="text-zinc-400 text-sm">Analysing transactions…</p>
          ) : income.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
              <CalendarClock size={32} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">No recurring income detected yet.</p>
            </div>
          ) : (
            <SubTable
              subs={income}
              accountName={accountName}
              catName={catName}
              isIncome={true}
              onDismiss={handleDismiss}
              dismissingPayee={dismissingPayee}
            />
          )}
        </>
      )}

      {/* Forecast tab */}
      {tab === 'forecast' && (
        <>
          <div className="flex items-center gap-3">
            <span className="text-zinc-400 text-sm">Show next</span>
            {[30, 60, 90].map((d) => (
              <button
                key={d}
                onClick={() => setForecastDays(d)}
                className={`px-3 py-1 rounded text-sm transition-colors ${
                  forecastDays === d
                    ? 'bg-indigo-600 text-white'
                    : 'bg-zinc-800 text-zinc-400 hover:text-white'
                }`}
              >
                {d} days
              </button>
            ))}
          </div>

          {forecastLoading ? (
            <p className="text-zinc-400 text-sm">Loading forecast…</p>
          ) : forecast.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
              <TrendingUp size={32} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">No upcoming bills found in this window.</p>
            </div>
          ) : (
            <div className="space-y-2">
              {forecast.map((day) => {
                const dayTotal = day.events.reduce((s, e) => s + parseFloat(e.amount), 0)
                return (
                  <div key={day.date} className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-3">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-medium text-white">{day.date}</span>
                      <span className="text-sm text-zinc-400">{fmt(dayTotal.toFixed(2))}</span>
                    </div>
                    <div className="space-y-1">
                      {day.events.map((ev, i) => (
                        <div key={i} className="flex items-center justify-between text-xs">
                          <span className="text-zinc-300">{ev.payee}</span>
                          <span className="text-zinc-400 tabular-nums">{fmt(ev.amount)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </>
      )}

      {/* Dismissed tab */}
      {tab === 'dismissed' && (
        <>
          {dismissedLoading ? (
            <p className="text-zinc-400 text-sm">Loading…</p>
          ) : dismissed.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
              <p className="text-sm">No hidden payees. Use the × button on any row to hide it.</p>
            </div>
          ) : (
            <div className="rounded-xl border border-zinc-800 overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 bg-zinc-900/60">
                    <th className="px-4 py-3 text-left text-zinc-400 font-medium">Payee</th>
                    <th className="px-4 py-3 w-24" />
                  </tr>
                </thead>
                <tbody>
                  {dismissed.map((d) => (
                    <tr key={d.id} className="border-b border-zinc-800/50 last:border-0">
                      <td className="px-4 py-3 text-zinc-300">{d.payee}</td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => undismissMutation.mutate(d.id)}
                          disabled={undismissMutation.isPending}
                          className="flex items-center gap-1.5 text-xs text-zinc-500 hover:text-white transition-colors disabled:opacity-40 ml-auto"
                        >
                          <RotateCcw size={12} />
                          Restore
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
