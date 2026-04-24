import { z } from 'zod'

export const loginSchema = z.object({
  email: z.string().email('Invalid email'),
  password: z.string().min(1, 'Password is required'),
})

export const registerSchema = loginSchema.extend({
  household_name: z.string().min(1).default('My Household'),
})

export const userSchema = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  is_totp_enabled: z.boolean(),
})

export const accountSchema = z.object({
  name: z.string().min(1, 'Name is required'),
  type: z.enum(['checking', 'savings', 'credit_card', 'loan', 'mortgage', 'investment', 'cash', 'other']),
  currency: z.string().length(3),
  subtype: z.string().optional(),
  institution: z.string().optional(),
  include_in_net_worth: z.boolean(),
})

export const transactionSchema = z.object({
  account_id: z.string().min(1, 'Account is required'),
  date: z.string().min(1),
  amount: z.string().min(1),
  payee: z.string(),
  memo: z.string(),
  category_id: z.string().uuid().nullable().optional(),
  cleared: z.boolean(),
})

export const categorySchema = z.object({
  name: z.string().min(1, 'Name is required'),
  type: z.enum(['income', 'expense', 'transfer']).default('expense'),
  group_name: z.string().optional(),
  rollover_behavior: z.enum(['carry_positive', 'carry_negative', 'reset']).default('reset'),
})

export type LoginForm = z.infer<typeof loginSchema>
export type RegisterForm = z.infer<typeof registerSchema>
export type User = z.infer<typeof userSchema>
export type AccountForm = z.infer<typeof accountSchema>
export type TransactionForm = z.infer<typeof transactionSchema>
export type CategoryForm = z.infer<typeof categorySchema>
