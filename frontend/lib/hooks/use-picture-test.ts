'use client';

import { useMutation } from '@tanstack/react-query';
import { useSession } from 'next-auth/react';
import { api } from '@/lib/api';
import { applySessionToken } from '@/lib/hooks/use-session-token';

// Compare picture models (our fork, owner only): one item's catalogue photo made three ways.
export type PictureVariantKey = 'standard' | 'half' | 'lite';

export interface PictureVariant {
  variant: PictureVariantKey;
  model: string;
  status: 'ready' | 'failed';
  draft_id: string | null;
  preview: string | null;
  cost_eur: number | null;
}

export interface PictureTest {
  status: 'ready' | 'ai_disabled' | 'over_limit';
  variants: PictureVariant[];
}

export function usePictureTest() {
  const { data: session } = useSession();
  return useMutation({
    meta: { toastsOwnErrors: true },
    mutationFn: async (itemId: string) => {
      applySessionToken(session);
      return api.post<PictureTest>(`/items/${itemId}/picture-test`);
    },
  });
}
