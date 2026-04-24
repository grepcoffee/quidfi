import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'

export interface BudgetCategory {
  category_id: string
  category_name: string
  group_name: string | null
  category_type: string
  rollover_behavior: string
  budgeted: string
  rollover: string
  effective_budget: string
  actual: string
  remaining: string
}

export interface BudgetMonth {
  year: number
  month: number
  categories: BudgetCategory[]
  total_budgeted: string
  total_actual: string
  total_remaining: string
}

export function useBudget(year: number, month: number) {
  return useQuery<BudgetMonth>({
    queryKey: ['budget', year, month],
    queryFn: () => api.get(`/budgets?year=${year}&month=${month}`),
  })
}

export function useSetBudget() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ category_id, year, month, amount }: {
      category_id: string
      year: number
      month: number
      amount: string
    }) =>
      api.put(`/budgets/${category_id}?year=${year}&month=${month}`, { amount }),
    onSuccess: (_data, { year, month }) => {
      qc.invalidateQueries({ queryKey: ['budget', year, month] })
    },
  })
}
