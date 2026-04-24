export interface User {
  id: string
  email: string
  is_totp_enabled: boolean
}

export interface Account {
  id: string
  name: string
  type: string
  currency: string
  subtype: string | null
  institution: string | null
  is_closed: boolean
  include_in_net_worth: boolean
  balance: string
  last_reconciled_at: string | null
  last_reconciled_balance: string | null
}

export interface Category {
  id: string
  name: string
  type: 'income' | 'expense' | 'transfer'
  group_name: string | null
  rollover_behavior: string
}

export interface Split {
  id: string
  category_id: string | null
  amount: string
  memo: string
}

export interface Transaction {
  id: string
  account_id: string
  date: string
  amount: string
  payee: string
  memo: string
  category_id: string | null
  category_source: 'rule' | 'history' | 'ai' | 'ai_web' | 'manual' | null
  cleared: boolean
  reconciled: boolean
  splits: Split[]
}

export interface CategorizeTransactionsResult {
  updated: number
  skipped: number
  errors: string[]
}

export interface ImportBatch {
  id: string
  account_id: string
  filename: string
  imported_at: string
  row_count: number
  rolled_back_at: string | null
}

export interface Rule {
  id: string
  name: string
  priority: number
  match_payee_regex: string | null
  match_amount_min: string | null
  match_amount_max: string | null
  match_account_id: string | null
  action_category_id: string | null
  action_payee: string | null
  action_tags: string[]
}

export interface DashboardCategorySpend {
  id: string
  name: string
  group_name: string | null
  spent: string
  tx_count: number
  share_of_spend: number
}

export interface DashboardAdvice {
  headline: string
  summary: string
  focus_category_name: string | null
  ideas: string[]
  wealth_moves: string[]
  disclaimer: string
  generated_by: string
}

export interface TxPreview {
  id: string
  date: string
  amount: string
}

export interface Subscription {
  payee: string
  frequency: 'weekly' | 'biweekly' | 'monthly' | 'quarterly'
  avg_amount: string
  monthly_equivalent: string
  last_date: string
  next_expected: string
  account_id: string
  category_id: string | null
  occurrence_count: number
  matched_transactions: TxPreview[]
}

export interface DismissedSubscription {
  id: string
  payee: string
}

export interface ForecastEvent {
  payee: string
  amount: string
  account_id: string
  category_id: string | null
}

export interface ForecastDay {
  date: string
  events: ForecastEvent[]
}

export interface SavingsGoal {
  id: string
  name: string
  target_amount: string
  current_amount: string
  target_date: string | null
  color: string
  account_id: string | null
}

export interface DashboardInsights {
  days: number
  from_date: string
  to_date: string
  total_spent: string
  total_income: string
  net_cashflow: string
  net_worth: string
  liability_balance: string
  spending_by_category: DashboardCategorySpend[]
  advice: DashboardAdvice
}
