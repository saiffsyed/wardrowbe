'use client';

import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { useAIUsage, type AIFeatureUse } from '@/lib/hooks/use-ai-usage';

const FEATURE_KEYS = ['tagging', 'labels', 'find_online', 'catalogue_photo', 'picture_test', 'suggestions', 'split', 'other'];

function euros(amount: number, locale: string, small = false) {
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: 2,
    maximumFractionDigits: small ? 4 : 2,
  }).format(amount);
}

function monthName(month: string, locale: string) {
  const [year, number] = month.split('-').map(Number);
  return new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric' }).format(new Date(year, number - 1, 1));
}

// More → AI spend (owner only): the month's AI cost against the limit, and what each kind of
// request cost, so cheaper models can be tried where they do as well.
export function AISpendScreen() {
  const t = useTranslations('wardrobe.closet.aiSpend');
  const locale = useLocale();
  const [month, setMonth] = useState<string | undefined>();
  const { data, isLoading } = useAIUsage(month);

  if (isLoading) return <div className="mx-auto h-64 max-w-2xl animate-pulse rounded-2xl bg-foreground/[0.05]" />;
  if (!data?.allowed || !data.month) return null;

  const at = data.months.indexOf(data.month);
  const older = data.months[at + 1];
  const newer = at > 0 ? data.months[at - 1] : undefined;
  const total = data.total_eur ?? 0;
  const limit = data.limit_eur ?? 0;
  const share = limit > 0 ? Math.min(1, total / limit) : 0;

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <h1 className="text-[28px] font-bold leading-tight tracking-tight">{t('title')}</h1>

      <div className="flex items-center justify-between">
        <button
          type="button"
          aria-label={t('older')}
          disabled={!older}
          onClick={() => setMonth(older)}
          className="flex h-9 w-9 items-center justify-center rounded-full border disabled:opacity-30"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        </button>
        <span className="text-[15px] font-semibold capitalize">{monthName(data.month, locale)}</span>
        <button
          type="button"
          aria-label={t('newer')}
          disabled={!newer}
          onClick={() => setMonth(newer)}
          className="flex h-9 w-9 items-center justify-center rounded-full border disabled:opacity-30"
        >
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <section className="space-y-3 rounded-2xl border bg-card p-5">
        <p className="flex items-baseline gap-2">
          <span className="text-4xl font-bold tracking-tight">{euros(total, locale)}</span>
          {limit > 0 && <span className="text-sm text-muted-foreground">{t('ofLimit', { limit: euros(limit, locale) })}</span>}
        </p>
        {limit > 0 && (
          <div className="h-2 overflow-hidden rounded-full bg-foreground/[0.08]" role="presentation">
            <div
              className={`h-full rounded-full ${share >= 0.8 ? 'bg-amber-500' : 'bg-primary'}`}
              style={{ width: `${Math.max(share * 100, total > 0 ? 2 : 0)}%` }}
            />
          </div>
        )}
      </section>

      {data.features.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">{t('nothing')}</p>
      ) : (
        <ul className="divide-y overflow-hidden rounded-2xl border bg-card">
          {data.features.map((use) => (
            <FeatureRow key={use.feature} use={use} locale={locale} />
          ))}
        </ul>
      )}
    </div>
  );
}

function FeatureRow({ use, locale }: { use: AIFeatureUse; locale: string }) {
  const t = useTranslations('wardrobe.closet.aiSpend');
  const [open, setOpen] = useState(false);
  const name = FEATURE_KEYS.includes(use.feature) ? t(`features.${use.feature}`) : use.feature;
  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-accent/50"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] font-medium">{name}</span>
          <span className="block text-xs text-muted-foreground">
            {t('uses', { count: use.calls })}
            {use.per_call_eur != null && ` · ${t('each', { cost: euros(use.per_call_eur, locale, true) })}`}
          </span>
        </span>
        <span className="text-[15px] font-semibold tabular-nums">{euros(use.cost_eur, locale, use.cost_eur < 0.01)}</span>
      </button>
      {open && (
        <ul className="space-y-1 px-4 pb-3">
          {use.models.map((model) => (
            <li key={model.model} className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
              <span className="min-w-0 truncate font-mono">{model.model}</span>
              <span className="shrink-0 tabular-nums">
                {t('uses', { count: model.calls })} · {euros(model.cost_eur, locale, true)}
              </span>
            </li>
          ))}
          {use.unpriced_calls > 0 && <li className="text-xs text-amber-600">{t('unpriced', { count: use.unpriced_calls })}</li>}
        </ul>
      )}
    </li>
  );
}
