import { useRef, useState } from 'react'
import { UploadIcon } from '../ui/icons'

const ACCEPTED = ['.stl', '.obj', '.3mf']

export function FileDropzone({
  onFiles,
  onError,
  disabled = false,
}: {
  onFiles: (files: File[]) => void
  onError?: (message: string) => void
  disabled?: boolean
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const handleFiles = (list: FileList | null) => {
    if (!list || list.length === 0) return
    const accepted: File[] = []
    Array.from(list).forEach((file) => {
      const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
      if (!ACCEPTED.includes(ext)) {
        onError?.(`«${file.name}»: поддерживаются только STL, OBJ и 3MF`)
        return
      }
      accepted.push(file)
    })
    if (accepted.length) onFiles(accepted)
  }

  return (
    <div
      className={`dropzone${dragging ? ' is-dragging' : ''}${disabled ? ' is-disabled' : ''}`}
      role="button"
      tabIndex={0}
      aria-label="Загрузить файлы модели"
      onClick={() => !disabled && inputRef.current?.click()}
      onKeyDown={(event) => {
        if (!disabled && (event.key === 'Enter' || event.key === ' ')) {
          event.preventDefault()
          inputRef.current?.click()
        }
      }}
      onDragOver={(event) => {
        event.preventDefault()
        if (!disabled) setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (!disabled) handleFiles(event.dataTransfer.files)
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED.join(',')}
        multiple
        hidden
        onChange={(event) => {
          handleFiles(event.target.files)
          event.target.value = ''
        }}
      />
      <span className="dropzone-icon">
        <UploadIcon size={26} />
      </span>
      <strong>{dragging ? 'Отпустите файлы' : 'Перетащите модель сюда'}</strong>
      <span className="dropzone-hint">STL, OBJ или 3MF · до 200 МБ · можно несколько</span>
      <span className="dropzone-link">или выберите файлы на компьютере</span>
    </div>
  )
}
