import { AlertTriangle, ArrowLeftRight, CreditCard, PiggyBank, Sparkles, TrendingDown, TrendingUp } from 'lucide-react'
import { useAccounts } from '@/features/accounts/useAccounts'
import { useCategories, useSeedCategories } from '@/features/categories/useCategories'
import { useTransactions } from '@/features/transactions/useTransactions'
import { useDashboardInsights, useSpendingAlerts } from './useDashboard'

const LIABILITY_TYPES = new Set(['credit_card', 'loan', 'mortgage'])
const LIABILITY_CREDIT_HINTS = ['payment', 'autopay', 'refund', 'credit', 'reward']

function formatCurrency(n: number) {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(n)
}

function formatSignedCurrency(n: number) {
  return `${n < 0 ? '-' : '+'}${formatCurrency(Math.abs(n))}`
}

function formatPercent(n: number) {
  return `${Math.round(n * 100)}%`
}

function formatDateLabel(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  })
}

function isLiability(type?: string) {
  return type ? LIABILITY_TYPES.has(type) : false
}

function accountEffectiveBalance(account: { type: string; balance: string }) {
  const b = parseFloat(account.balance)
  return isLiability(account.type) ? -Math.abs(b) : b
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

export function DashboardPage() {
  const { data: accounts } = useAccounts()
  const { data: transactions } = useTransactions({ limit: 5 })
  const { data: categories } = useCategories()
  const { data: insights, isLoading: insightsLoading, error: insightsError } = useDashboardInsights(30)
  const { data: alertsData } = useSpendingAlerts()
  const seedCategories = useSeedCategories()

  const netWorth = (accounts ?? [])
    .filter(a => a.include_in_net_worth)
    .reduce((sum, a) => sum + accountEffectiveBalance(a), 0)
  const accountsById = Object.fromEntries((accounts ?? []).map(account => [account.id, account]))
  const hasCategories = (categories?.length ?? 0) > 0

  const totalSpent = parseFloat(insights?.total_spent ?? '0')
  const totalIncome = parseFloat(insights?.total_income ?? '0')
  const netCashflow = parseFloat(insights?.net_cashflow ?? '0')
  const liabilityBalance = parseFloat(insights?.liability_balance ?? '0')

  return (
    <div className="p-4 md:p-8">
      <h1 className="text-2xl font-semibold mb-6">Dashboard</h1>

      {!hasCategories && (
        <div className="mb-6 bg-blue-500/10 border border-blue-500/30 rounded-xl p-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <span className="text-sm text-blue-300">No categories yet. Seed default categories to get started.</span>
          <button
            onClick={() => seedCategories.mutate()}
            disabled={seedCategories.isPending}
            className="text-sm bg-blue-600 hover:bg-blue-500 px-4 py-1.5 rounded-lg transition-colors disabled:opacity-50"
          >
            Seed Categories
          </button>
        </div>
      )}

      {(alertsData?.alerts.length ?? 0) > 0 && (
        <div className="mb-6 bg-zinc-900 border border-zinc-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={15} className="text-amber-400" />
            <span className="text-sm font-medium text-amber-400">Spending Alerts</span>
            <span className="text-xs text-zinc-500 ml-1">vs your {90}-day average</span>
          </div>
          <div className="space-y-2">
            {alertsData!.alerts.slice(0, 5).map(alert => (
              <div key={alert.category_id} className="flex items-center justify-between text-sm">
                <div className="flex items-center gap-2">
                  <span className="text-zinc-300">{alert.category_name}</span>
                  {alert.group_name && <span className="text-xs text-zinc-500">{alert.group_name}</span>}
                </div>
                {alert.alert_type === 'overspend' ? (
                  <div className="flex items-center gap-3 text-right">
                    <span className="text-zinc-400 text-xs">
                      avg {new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(parseFloat(alert.baseline_avg))}
                    </span>
                    <span className="text-amber-400 font-medium">
                      {new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(parseFloat(alert.current_spent))}
                    </span>
                    <span className="text-[11px] px-1.5 py-0.5 rounded border border-amber-500/30 bg-amber-500/10 text-amber-300">
                      {alert.multiplier.toFixed(1)}×
                    </span>
                  </div>
                ) : (
                  <div className="flex items-center gap-3 text-right">
                    <span className="text-zinc-400 text-xs">new this period</span>
                    <span className="text-blue-400 font-medium">
                      {new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(parseFloat(alert.current_spent))}
                    </span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 mb-8 md:grid-cols-3">
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-zinc-400 text-sm mb-2">
            <TrendingUp size={16} />
            Net Worth
          </div>
          <div className={`text-2xl font-bold ${netWorth < 0 ? 'text-red-400' : 'text-white'}`}>
            {formatCurrency(netWorth)}
          </div>
        </div>
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-zinc-400 text-sm mb-2">
            <CreditCard size={16} />
            Accounts
          </div>
          <div className="text-2xl font-bold">{accounts?.length ?? 0}</div>
        </div>
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-zinc-400 text-sm mb-2">
            <ArrowLeftRight size={16} />
            Recent Transactions
          </div>
          <div className="text-2xl font-bold">{transactions?.length ?? 0}</div>
        </div>
      </div>

      {(insightsLoading || insights || insightsError) && (
        <div className="grid gap-4 mb-8 xl:grid-cols-[1.15fr_0.85fr]">
          <section className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
            <div className="flex items-start justify-between gap-4 mb-5">
              <div>
                <h2 className="text-lg font-medium">Spending Story</h2>
                <p className="text-sm text-zinc-500 mt-1">
                  {insights
                    ? `${formatDateLabel(insights.from_date)} to ${formatDateLabel(insights.to_date)}`
                    : 'Loading your last 30 days…'}
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs uppercase tracking-wide text-zinc-500">Last 30 Days</div>
                <div className="text-lg font-semibold text-red-300">
                  {insights ? formatCurrency(totalSpent) : '—'}
                </div>
              </div>
            </div>

            {insights && (
              <div className="grid grid-cols-1 gap-3 mb-5 sm:grid-cols-3">
                <div className="rounded-xl border border-zinc-800 bg-zinc-950/50 p-3">
                  <div className="text-xs uppercase tracking-wide text-zinc-500 mb-1">Income</div>
                  <div className="font-semibold text-green-300">{formatCurrency(totalIncome)}</div>
                </div>
                <div className="rounded-xl border border-zinc-800 bg-zinc-950/50 p-3">
                  <div className="text-xs uppercase tracking-wide text-zinc-500 mb-1">Net Flow</div>
                  <div className={`font-semibold ${netCashflow < 0 ? 'text-red-300' : 'text-green-300'}`}>
                    {formatSignedCurrency(netCashflow)}
                  </div>
                </div>
                <div className="rounded-xl border border-zinc-800 bg-zinc-950/50 p-3">
                  <div className="text-xs uppercase tracking-wide text-zinc-500 mb-1">Liabilities</div>
                  <div className="font-semibold text-amber-200">{formatCurrency(liabilityBalance)}</div>
                </div>
              </div>
            )}

            {insightsLoading && (
              <div className="text-sm text-zinc-500">Crunching category totals and building your local summary…</div>
            )}

            {!insightsLoading && insightsError && (
              <div className="text-sm text-amber-300">
                The spending breakdown could not load right now.
              </div>
            )}

            {insights && insights.spending_by_category.length === 0 && (
              <div className="text-sm text-zinc-500">
                No categorized expense spending showed up in this window yet.
              </div>
            )}

            {insights && insights.spending_by_category.length > 0 && (
              <div className="space-y-3 max-h-[28rem] overflow-y-auto pr-1">
                {insights.spending_by_category.map(category => (
                  <div key={category.id} className="rounded-xl border border-zinc-800 bg-zinc-950/40 p-3">
                    <div className="flex items-start justify-between gap-3 mb-2">
                      <div>
                        <div className="font-medium text-zinc-100">{category.name}</div>
                        <div className="text-xs text-zinc-500">
                          {category.group_name ? `${category.group_name} · ` : ''}
                          {category.tx_count} transaction{category.tx_count !== 1 ? 's' : ''}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-mono font-medium text-red-300">
                          {formatCurrency(parseFloat(category.spent))}
                        </div>
                        <div className="text-xs text-zinc-500">{formatPercent(category.share_of_spend)}</div>
                      </div>
                    </div>
                    <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-red-500 via-amber-400 to-yellow-300"
                        style={{ width: `${Math.max(category.share_of_spend * 100, 6)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="bg-[radial-gradient(circle_at_top,_rgba(245,158,11,0.18),_transparent_42%),linear-gradient(180deg,_rgba(24,24,27,1),_rgba(9,9,11,1))] border border-amber-500/20 rounded-2xl p-5">
            <div className="flex items-start justify-between gap-4 mb-4">
              <div>
                <div className="flex items-center gap-2 text-amber-200">
                  <Sparkles size={16} />
                  <h2 className="text-lg font-medium">Quidfi Coach</h2>
                </div>
                <p className="text-sm text-zinc-400 mt-1">
                  Local {insights?.advice.generated_by === 'ollama' ? 'Ollama analysis' : 'fallback coaching'} from your recent spending.
                </p>
              </div>
              <div className="text-[11px] uppercase tracking-wide px-2 py-1 rounded-full border border-amber-500/30 bg-amber-500/10 text-amber-200">
                Informational
              </div>
            </div>

            {insightsLoading && (
              <div className="text-sm text-zinc-400">
                Generating a fun local money summary with spending advice…
              </div>
            )}

            {!insightsLoading && insightsError && (
              <div className="text-sm text-amber-300">
                The coach summary is unavailable right now, but your spending totals still loaded.
              </div>
            )}

            {insights && (
              <div className="space-y-5">
                <div>
                  <div className="text-xl font-semibold text-white">{insights.advice.headline}</div>
                  <p className="text-sm text-zinc-300 mt-2 leading-6">{insights.advice.summary}</p>
                  {insights.advice.focus_category_name && (
                    <div className="mt-3 inline-flex items-center gap-2 rounded-full border border-zinc-700 bg-zinc-900/70 px-3 py-1 text-xs text-zinc-300">
                      <TrendingDown size={12} />
                      Watch {insights.advice.focus_category_name}
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-zinc-800 bg-zinc-950/50 p-4">
                  <div className="flex items-center gap-2 text-sm font-medium text-zinc-100 mb-3">
                    <PiggyBank size={15} />
                    Save More
                  </div>
                  <ul className="space-y-2 text-sm text-zinc-300">
                    {insights.advice.ideas.map((idea, index) => (
                      <li key={index} className="flex gap-2">
                        <span className="text-amber-300">•</span>
                        <span>{idea}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-xl border border-zinc-800 bg-zinc-950/50 p-4">
                  <div className="flex items-center gap-2 text-sm font-medium text-zinc-100 mb-3">
                    <TrendingUp size={15} />
                    Build Wealth
                  </div>
                  <ul className="space-y-2 text-sm text-zinc-300">
                    {insights.advice.wealth_moves.map((move, index) => (
                      <li key={index} className="flex gap-2">
                        <span className="text-green-300">•</span>
                        <span>{move}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <p className="text-xs text-zinc-500">
                  {insights.advice.disclaimer} All analysis stays local in your setup.
                </p>
              </div>
            )}
          </section>
        </div>
      )}

      {(accounts?.length ?? 0) > 0 && (
        <div className="mb-8">
          <h2 className="text-lg font-medium mb-3">Accounts</h2>
          <div className="space-y-2">
            {accounts!.map(a => (
              <div key={a.id} className="bg-zinc-900 border border-zinc-800 rounded-xl px-5 py-3 flex items-center justify-between gap-4">
                <div>
                  <span className="font-medium">{a.name}</span>
                  {a.institution && <span className="text-zinc-500 text-sm ml-2">{a.institution}</span>}
                </div>
                <span className={`font-mono font-medium ${accountEffectiveBalance(a) < 0 ? 'text-red-400' : 'text-green-400'}`}>
                  {formatCurrency(Math.abs(accountEffectiveBalance(a)))}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {(transactions?.length ?? 0) > 0 && (
        <div>
          <h2 className="text-lg font-medium mb-3">Recent Transactions</h2>
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <tbody>
                {transactions!.map(tx => {
                  const displayAmount = transactionEffectiveAmount(tx, accountsById)
                  return (
                    <tr key={tx.id} className="border-b border-zinc-800/50 last:border-0">
                      <td className="px-4 py-3 text-zinc-400 w-28">{tx.date}</td>
                      <td className="px-4 py-3 font-medium">{tx.payee || <span className="text-zinc-500 italic">—</span>}</td>
                      <td className={`px-4 py-3 text-right font-mono font-medium ${displayAmount < 0 ? 'text-red-400' : 'text-green-400'}`}>
                        {displayAmount < 0 ? '-' : '+'}{formatCurrency(Math.abs(displayAmount))}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {(accounts?.length ?? 0) === 0 && (
        <div className="text-center py-16 text-zinc-500">
          <p className="text-lg">Welcome to Quidfi!</p>
          <p className="text-sm mt-1">Head to <a href="/accounts" className="text-blue-400 hover:text-blue-300">Accounts</a> to add your first account.</p>
        </div>
      )}
    </div>
  )
}
