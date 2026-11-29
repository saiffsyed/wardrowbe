'use client';

import { useQuery } from '@tanstack/react-query';
import { useSession } from 'next-auth/react';
import { api } from '@/lib/api';
import { queryKeys } from '@/lib/hooks/query-keys';
import { useSetTokenIfAvailable } from '@/lib/hooks/use-session-token';

// What each kind of AI request cost (our fork). Only the household's owner is allowed to see it.
export interface AIModelUse {
  model: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_eur: number;
}

export interface AIFeatureUse {
  feature: string;
  calls: number;
  cost_eur: number;
  per_call_eur: number | null;
  unpriced_calls: number;
  models: AIModelUse[];
}

export interface AIUsage {
  allowed: boolean;
  month: string | null;
  months: string[];
  limit_eur: number | null;
  total_eur: number | null;
  features: AIFeatureUse[];
}

export function useAIUsage(month?: string) {
  const { status } = useSession();
  useSetTokenIfAvailable();
  return useQuery({
    queryKey: queryKeys.aiUsage(month ?? ''),
    queryFn: () => api.get<AIUsage>('/ai/usage', { params: month ? { month } : undefined }),
    enabled: status !== 'loading',
  });
}
