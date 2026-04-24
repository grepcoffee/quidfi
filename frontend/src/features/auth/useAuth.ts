import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '@/lib/api'
import type { LoginForm, User } from '@/lib/schemas'

export function useCurrentUser() {
  return useQuery<User, ApiError>({
    queryKey: ['me'],
    queryFn: () => api.get<User>('/auth/me'),
    retry: false,
    staleTime: 1000 * 60 * 5,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation<User, ApiError, LoginForm>({
    mutationFn: (data) => api.post<User>('/auth/login', data),
    onSuccess: (user) => {
      qc.setQueryData(['me'], user)
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation<void, ApiError, void>({
    mutationFn: () => api.post<void>('/auth/logout', {}),
    onSuccess: () => {
      qc.setQueryData(['me'], null)
      qc.clear()
    },
  })
}
