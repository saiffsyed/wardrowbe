import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { OutfitPiecesCheck } from '@/components/wardrobe/outfit-pieces'
import type { Item } from '@/lib/types'

const add = vi.fn()
let detection: { status: string; isSuccess: boolean; isError: boolean; data?: unknown }

vi.mock('@/lib/hooks/use-outfit-pieces', () => ({ useOutfitPieces: () => ({ mutate: add, isPending: false }) }))
vi.mock('@/lib/hooks/use-split', () => ({ useGarmentDetection: () => detection }))
vi.mock('@/lib/hooks/use-translated-constants', () => ({
  useTypeLabel: () => (type: string) => type,
  useColorLabel: () => (colour: string) => colour,
}))

const ITEM = { id: 'item-1', image_url: '/selfie.jpg', tags: {} } as unknown as Item
const POLO = { left: 0.1, top: 0.1, width: 0.8, height: 0.3, type: 'polo', colors: ['maroon'] }
const JEANS = { left: 0.1, top: 0.4, width: 0.8, height: 0.5, type: 'jeans', colors: ['gray'] }
const found = (garments: unknown[]) => ({ status: 'success', isSuccess: true, isError: false, data: { garments } })

beforeEach(() => add.mockReset())

describe('OutfitPiecesCheck', () => {
  it('stays quiet for a photo of one piece', () => {
    detection = found([POLO])
    const onDone = vi.fn()
    const { container } = render(<OutfitPiecesCheck item={ITEM} onDone={onDone} />)
    expect(container).toBeEmptyDOMElement()
    expect(onDone).toHaveBeenCalled()
  })

  it('offers each piece, ticked, with catalogue photos on', () => {
    detection = found([POLO, JEANS])
    render(<OutfitPiecesCheck item={ITEM} onDone={vi.fn()} />)
    expect(screen.getByText('polo')).toBeInTheDocument()
    expect(screen.getByText('jeans')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('checkbox')[1])
    fireEvent.click(screen.getByRole('button', { name: /add/i }))
    expect(add.mock.calls[0][0]).toEqual({ itemId: 'item-1', pieces: [POLO], catalogue: true })
  })
})
