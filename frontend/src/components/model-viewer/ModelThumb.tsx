import { useState } from 'react'
import { filesApi } from '../../api/client'
import type { ModelFile } from '../../types'

/** Лёгкий PNG-скриншот модели; пока его нет — бейдж с расширением файла. */
export function ModelThumb({ file }: { file: ModelFile }) {
  const [failed, setFailed] = useState(false)
  const ext = file.ext.replace('.', '').toUpperCase()

  if (!file.has_preview || failed) {
    return <span className="file-ext">{ext}</span>
  }

  return (
    <span className="model-thumb">
      <img
        src={filesApi.previewUrl(file.id)}
        alt=""
        width={140}
        height={110}
        loading="lazy"
        decoding="async"
        onError={() => setFailed(true)}
      />
    </span>
  )
}
