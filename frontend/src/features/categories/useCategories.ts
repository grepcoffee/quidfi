import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Category } from '@/lib/types'

export interface PayeeSummary {
  payee: string
  tx_count: number
  total_amount: string
}

export interface CategoryWithPayees {
  id: string | null
  name: string
  group_name: string | null
  type: 'income' | 'expense' | 'transfer' | null
  payees: PayeeSummary[]
}

export function useCategories() {
  return useQuery<Category[]>({
    queryKey: ['categories'],
    queryFn: () => api.get('/categories'),
  })
}

export function useCategoriesWithPayees() {
  return useQuery<CategoryWithPayees[]>({
    queryKey: ['categories-with-payees'],
    queryFn: () => api.get('/categories/with-payees'),
  })
}

export function useReclassifyPayee() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ payee, new_category_id }: { payee: string; new_category_id: string }) =>
      api.post('/transactions/reclassify-payee', { payee, new_category_id }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['categories-with-payees'] })
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
    },
  })
}

export function useCreateCategory() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: { name: string; group_name: string | null; type: 'income' | 'expense' | 'transfer' }) =>
      api.post<Category>('/categories', data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['categories'] })
      qc.invalidateQueries({ queryKey: ['categories-with-payees'] })
    },
  })
}

export function useCategorizeUncategorized() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<{ updated: number; skipped: number; errors: string[] }>('/transactions/categorize-uncategorized', {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['categories-with-payees'] })
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
    },
  })
}

export function useSeedCategories() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<Category[]>('/categories/seed', {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['categories'] })
      qc.invalidateQueries({ queryKey: ['categories-with-payees'] })
    },
  })
}
