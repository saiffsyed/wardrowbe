'use client';

import { ChevronLeft, ChevronRight, Loader2, MoreHorizontal, Plus, Star, Trash2 } from 'lucide-react';
import Image from 'next/image';
import { useTranslations } from 'next-intl';
import { useRef, useState, type ReactNode } from 'react';
import { toast } from 'sonner';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { getErrorMessage } from '@/lib/api';
import { useAddItemImage, useDeleteItemImage, useSetPrimaryImage } from '@/lib/hooks/use-items';
import { ACCEPTED_IMAGE_INPUT } from '@/lib/image-types';
import type { Item } from '@/lib/types';
import { deleteWithUndo } from '@/lib/undo';

const MAX_EXTRA_PHOTOS = 4;
const SWIPE_PX = 40;

export type PhotoSource = 'mine' | 'catalogue' | 'shop';

export interface Photo {
  // The extra photo's id; null for the main photo.
  id: string | null;
  path: string;
  url: string;
  thumb: string;
  source: PhotoSource;
}

// The main photo first, then the extra ones. Where a photo came from is kept on the item
// (tags.photo_sources, by file) when a shop or catalogue photo was taken on; others are the
// person's own.
export function itemPhotos(item: Item, mainUrl: string): Photo[] {
  const sources = ((item.tags as unknown as Record<string, unknown> | undefined)?.photo_sources ?? {}) as Record<string, string>;
  const sourceOf = (path: string): PhotoSource =>
    sources[path] === 'catalogue' || sources[path] === 'shop' ? (sources[path] as PhotoSource) : 'mine';
  const extras = [...(item.additional_images ?? [])].sort((a, b) => a.position - b.position);
  return [
    { id: null, path: item.image_path, url: mainUrl, thumb: item.thumbnail_url || mainUrl, source: sourceOf(item.image_path) },
    ...extras.map((img) => ({
      id: img.id,
      path: img.image_path,
      url: img.image_url,
      thumb: img.thumbnail_url || img.image_url,
      source: sourceOf(img.image_path),
    })),
  ];
}

interface ItemPhotosProps {
  item: Item;
  // The main photo's address, with a version so a rotated or cleaned photo reloads.
  mainUrl: string;
  isEditing: boolean;
  overlay?: ReactNode;
}

export function ItemPhotos({ item, mainUrl, isEditing, overlay }: ItemPhotosProps) {
  const t = useTranslations('wardrobe.closet.photos');
  const addImage = useAddItemImage();
  const deleteImage = useDeleteItemImage();
  const setPrimary = useSetPrimaryImage();
  // Photos deleted but still inside their Undo window, by file.
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [index, setIndex] = useState(0);
  const touchX = useRef<number | null>(null);

  const all = itemPhotos(item, mainUrl);
  const photos = all.filter((photo) => !hidden.has(photo.path));
  const current = Math.min(index, photos.length - 1);
  const photo = photos[current];
  // Labels only where it helps: once a shop or catalogue photo is among them.
  const labelled = photos.length > 1 && photos.some((p) => p.source !== 'mine');

  const go = (step: number) => setIndex((current + step + photos.length) % photos.length);

  const makeMain = (target: Photo) => {
    if (!target.id) return;
    setPrimary.mutate(
      { itemId: item.id, imageId: target.id },
      { onError: (error) => toast.error(getErrorMessage(error, t('failed'))) }
    );
    setIndex(0);
  };

  const remove = (target: Photo) => {
    const keep = (on: boolean) =>
      setHidden((previous) => {
        const next = new Set(previous);
        if (on) next.add(target.path);
        else next.delete(target.path);
        return next;
      });
    deleteWithUndo({
      message: t('deleted'),
      undoLabel: t('undo'),
      hide: () => {
        keep(true);
        setIndex(0);
      },
      restore: () => keep(false),
      commit: async () => {
        if (target.id) {
          await deleteImage.mutateAsync({ itemId: item.id, imageId: target.id });
          return;
        }
        // The main photo: the next one takes its place, then the old main (now an extra) goes.
        const next = all.find((p) => p.id && !hidden.has(p.path));
        if (!next?.id) return;
        await setPrimary.mutateAsync({ itemId: item.id, imageId: next.id });
        await deleteImage.mutateAsync({ itemId: item.id, imageId: next.id });
      },
      onError: (error) => toast.error(getErrorMessage(error, t('failed'))),
    });
  };

  if (!photo) return null;

  return (
    <div className="space-y-2">
      <div
        className="photo-ground relative aspect-square touch-pan-y overflow-hidden rounded-lg"
        onTouchStart={(event) => {
          touchX.current = event.touches?.[0]?.clientX ?? null;
        }}
        onTouchEnd={(event) => {
          const start = touchX.current;
          touchX.current = null;
          const end = event.changedTouches?.[0]?.clientX;
          if (start == null || end == null || photos.length < 2) return;
          if (end - start <= -SWIPE_PX) go(1);
          else if (end - start >= SWIPE_PX) go(-1);
        }}
      >
        <Image
          key={photo.path}
          src={photo.url}
          alt={item.name || ''}
          fill
          className="object-contain p-3"
          sizes="(max-width: 640px) 100vw, 50vw"
        />
        {labelled && (
          <span
            className={`absolute left-2 top-2 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
              photo.source === 'mine' ? 'bg-muted text-muted-foreground' : 'bg-primary text-primary-foreground'
            }`}
          >
            {t(photo.source)}
          </span>
        )}
        {photos.length > 1 && (
          <DropdownMenu>
            <DropdownMenuTrigger
              className="absolute right-2 top-2 flex h-8 w-8 items-center justify-center rounded-full bg-background/85 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              aria-label={t('more')}
            >
              <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {photo.id && (
                <DropdownMenuItem onClick={() => makeMain(photo)}>
                  <Star className="mr-2 h-4 w-4" aria-hidden="true" />
                  {t('makeMain')}
                </DropdownMenuItem>
              )}
              <DropdownMenuItem className="text-destructive focus:text-destructive" onClick={() => remove(photo)}>
                <Trash2 className="mr-2 h-4 w-4" aria-hidden="true" />
                {t('delete')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
        {photos.length > 1 && (
          <>
            <button
              type="button"
              aria-label={t('previous')}
              className="absolute left-1 top-1/2 hidden -translate-y-1/2 rounded-full bg-black/50 p-1 text-white hover:bg-black/70 sm:block"
              onClick={() => go(-1)}
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label={t('next')}
              className="absolute right-1 top-1/2 hidden -translate-y-1/2 rounded-full bg-black/50 p-1 text-white hover:bg-black/70 sm:block"
              onClick={() => go(1)}
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
            <div className="absolute bottom-2 left-1/2 flex -translate-x-1/2 gap-1.5">
              {photos.map((p, i) => (
                <span key={p.path} className={`h-1.5 w-1.5 rounded-full ${i === current ? 'bg-foreground/70' : 'bg-foreground/20'}`} />
              ))}
            </div>
          </>
        )}
        {overlay}
      </div>

      {(photos.length > 1 || isEditing) && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {photos.map((p, i) => (
            <button
              key={p.path}
              type="button"
              onClick={() => setIndex(i)}
              className="flex w-14 shrink-0 flex-col items-center gap-0.5"
              aria-label={labelled ? t(p.source) : t('photoNumber', { number: i + 1 })}
            >
              <span
                className={`photo-ground relative block h-14 w-14 overflow-hidden rounded-md border-2 ${
                  i === current ? 'border-primary' : 'border-transparent'
                }`}
              >
                <Image src={p.thumb} alt="" fill className="object-contain p-0.5" sizes="56px" />
                {i === 0 && (
                  <Star className="absolute right-0.5 top-0.5 h-3 w-3 fill-primary text-primary" aria-label={t('main')} />
                )}
              </span>
              {labelled && <span className="w-full truncate text-center text-[10px] text-muted-foreground">{t(p.source)}</span>}
            </button>
          ))}
          {isEditing && photos.length - 1 < MAX_EXTRA_PHOTOS && (
            <label className="flex h-14 w-14 shrink-0 cursor-pointer items-center justify-center rounded-md border-2 border-dashed border-muted-foreground/30 hover:border-primary/50">
              {addImage.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              )}
              <span className="sr-only">{t('add')}</span>
              <input
                type="file"
                accept={ACCEPTED_IMAGE_INPUT}
                className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) addImage.mutate({ itemId: item.id, file });
                  event.target.value = '';
                }}
              />
            </label>
          )}
        </div>
      )}
    </div>
  );
}
