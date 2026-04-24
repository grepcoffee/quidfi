import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { DashboardInsights } from '@/lib/types'

export function useDashboardInsights(days = 30) {
  return useQuery<DashboardInsights>({
    queryKey: ['dashboard-insights', days],
    queryFn: () => api.get(`/dashboard/insights?days=${days}`),
    staleTime: 5 * 60 * 1000,
  })
}

export interface SpendingAlert {
  category_id: string
  category_name: string
  group_name: string | null
  current_spent: string
  baseline_avg: string
  multiplier: number
  alert_type: 'overspend' | 'new_spending'
}

export interface AlertsData {
  alerts: SpendingAlert[]
  current_from: string
  current_to: string
  baseline_from: string
  baseline_to: string
}

export function useSpendingAlerts() {
  return useQuery<AlertsData>({
    queryKey: ['spending-alerts'],
    queryFn: () => api.get('/analytics/alerts'),
    staleTime: 10 * 60 * 1000,
  })
}
