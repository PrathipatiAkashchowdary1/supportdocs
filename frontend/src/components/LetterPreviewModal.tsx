import { PdfPreview } from './PdfPreview'
import { Modal } from './ui'
import { api } from '../services/api'
import type { Letter } from '../types'

/** Shows a generated PDF in a window, with zoom, paging and download, without leaving the list. */
export function LetterPreviewModal({ letter, onClose }: { letter: Pick<Letter, 'id' | 'letter_number' | 'letter_type'>; onClose: () => void }) {
  return (
    <Modal title={`${letter.letter_type} · ${letter.letter_number}`} onClose={onClose} wide>
      <PdfPreview shortcuts loadKey={`letter-${letter.id}`} filename={`${letter.letter_number}.pdf`} height="70vh"
        load={async () => ({ blob: await api.blob(`/api/letters/${letter.id}/download?inline=true`) })} />
    </Modal>
  )
}
