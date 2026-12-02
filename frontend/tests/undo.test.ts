import { QueryClient } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const toastMock = vi.fn();
vi.mock('sonner', () => ({ toast: (...args: unknown[]) => toastMock(...args) }));

import { itemPhotos } from '@/components/wardrobe/item-photos';
import type { Item } from '@/lib/types';
import { deleteWithUndo, dropFromCaches } from '@/lib/undo';

describe('delete with Undo', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    toastMock.mockReset();
  });
  afterEach(() => vi.useRealTimers());

  it('hides at once and deletes only when the bar runs out', async () => {
    const hide = vi.fn();
    const restore = vi.fn();
    const commit = vi.fn().mockResolvedValue(undefined);
    deleteWithUndo({ message: 'Photo deleted', undoLabel: 'Undo', hide, restore, commit });
    expect(hide).toHaveBeenCalled();
    expect(commit).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(5000);
    expect(commit).toHaveBeenCalledOnce();
    expect(restore).not.toHaveBeenCalled();
  });

  it('Undo puts it back and nothing is deleted', async () => {
    const restore = vi.fn();
    const commit = vi.fn().mockResolvedValue(undefined);
    deleteWithUndo({ message: 'm', undoLabel: 'Undo', hide: vi.fn(), restore, commit });
    toastMock.mock.calls[0][1].action.onClick();
    await vi.advanceTimersByTimeAsync(6000);
    expect(restore).toHaveBeenCalledOnce();
    expect(commit).not.toHaveBeenCalled();
  });

  it('a failed delete comes back', async () => {
    const restore = vi.fn();
    const onError = vi.fn();
    deleteWithUndo({ message: 'm', undoLabel: 'Undo', hide: vi.fn(), restore, onError, commit: () => Promise.reject(new Error('x')) });
    await vi.advanceTimersByTimeAsync(5000);
    expect(restore).toHaveBeenCalledOnce();
    expect(onError).toHaveBeenCalledOnce();
  });
});

describe('dropping a record from the caches', () => {
  it('works on lists, pages and counts', () => {
    const client = new QueryClient();
    client.setQueryData(['items', 'a'], { items: [{ id: '1' }, { id: '2' }], total: 2 });
    client.setQueryData(['items', 'b'], { pages: [{ outfits: [{ id: '1', items: [] }] }, { outfits: [{ id: '3' }] }] });
    client.setQueryData(['items', 'c'], [{ id: '1' }, { id: '4' }]);
    dropFromCaches(client, ['items'], '1');
    expect(client.getQueryData(['items', 'a'])).toEqual({ items: [{ id: '2' }], total: 1 });
    expect(client.getQueryData(['items', 'b'])).toEqual({ pages: [{ outfits: [] }, { outfits: [{ id: '3' }] }] });
    expect(client.getQueryData(['items', 'c'])).toEqual([{ id: '4' }]);
  });
});

describe('item photos', () => {
  const item = {
    image_path: 'u/new.jpg',
    thumbnail_url: 't-new',
    tags: { photo_sources: { 'u/new.jpg': 'catalogue' } },
    additional_images: [{ id: 'x', image_path: 'u/own.jpg', image_url: 'own', position: 0 }],
  } as unknown as Item;

  it('names the catalogue photo and the own one', () => {
    const photos = itemPhotos(item, 'main');
    expect(photos.map((p) => [p.id, p.source])).toEqual([
      [null, 'catalogue'],
      ['x', 'mine'],
    ]);
  });
});
