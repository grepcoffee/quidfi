import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { SavingsGoal } from '@/lib/types'

export function useGoals() {
  return useQuery<SavingsGoal[]>({
    queryKey: ['goals'],
    queryFn: () => api.get('/goals'),
  })
}

export function useCreateGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: {
      name: string
      target_amount: string
      current_amount?: string
      target_date?: string | null
      color?: string
      account_id?: string | null
    }) => api.post<SavingsGoal>('/goals', data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['goals'] }),
  })
}

export function useUpdateGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...data }: Partial<SavingsGoal> & { id: string }) =>
      api.patch<SavingsGoal>(`/goals/${id}`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['goals'] }),
  })
}

export function useDeleteGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/goals/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['goals'] }),
  })
}
