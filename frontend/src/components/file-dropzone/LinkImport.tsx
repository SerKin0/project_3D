import { useState } from 'react'
import { catalogApi, formatApiError } from '../../api/client'
import type { CatalogExtract, ModelFile } from '../../types'
import { useToast } from '../ui/Toast'
import { Spinner } from '../ui/Feedback'
import { AlertIcon, ArrowRightIcon, FileIcon, LinkIcon } from '../ui/icons'

export function LinkImport({ onImported }: { onImported: (file: ModelFile) => void }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [importingUrl, setImportingUrl] = useState<string | null>(null)
  const [result, setResult] = useState<CatalogExtract | null>(null)
  const [error, setError] = useState('')
  const { push } = useToast()

  const extract = async () => {
    if (!url.trim()) return
    setLoading(true)
    setError('')
    setResult(null)
    try {
      const data = await catalogApi.extract(url.trim())
      setResult(data)
    } catch (extractError) {
      setError(formatApiError(extractError))
    } finally {
      setLoading(false)
    }
  }

  const importFile = async (fileUrl: string, filename: string) => {
    if (!result) return
    setImportingUrl(fileUrl)
    setError('')
    try {
      const file = await catalogApi.importFile({
        url: result.url,
        file_url: fileUrl,
        filename,
      })
      onImported(file)
      push(`«${file.orig_filename}» импортирован`, 'success')
    } catch (importError) {
      setError(formatApiError(importError))
    } finally {
      setImportingUrl(null)
    }
  }

  return (
    <section className="card link-import">
      <div className="section-head">
        <div>
          <h2>
            <LinkIcon size={19} /> Импорт по ссылке
          </h2>
          <p>Вставьте ссылку на Printables, Thingiverse, MakerWorld, Cults3D или прямую ссылку на файл.</p>
        </div>
      </div>

      <div className="link-row">
        <input
          className="input"
          type="url"
          placeholder="https://www.printables.com/model/…"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') void extract()
          }}
        />
        <button type="button" className="btn btn-soft" onClick={() => void extract()} disabled={loading || !url.trim()}>
          {loading ? <Spinner /> : <ArrowRightIcon size={17} />}
          Прочитать
        </button>
      </div>

      {error ? (
        <div className="inline-error">
          <AlertIcon size={17} />
          {error}
        </div>
      ) : null}

      {result ? (
        <div className="import-result">
          <div className="import-preview">
            {result.image ? (
              <img
                src={result.image}
                alt=""
                loading="lazy"
                onError={(event) => {
                  event.currentTarget.style.display = 'none'
                }}
              />
            ) : (
              <span className="import-preview-fallback">
                <FileIcon size={26} />
              </span>
            )}
          </div>
          <div className="import-copy">
            <span className="import-site">{result.site}</span>
            <strong>{result.title}</strong>
            {result.description ? <p>{result.description}</p> : null}
            <div className="import-files">
              {result.files.map((file) => (
                <button
                  key={file.url}
                  type="button"
                  className="btn btn-soft btn-sm"
                  disabled={importingUrl !== null}
                  onClick={() => void importFile(file.url, file.name)}
                >
                  {importingUrl === file.url ? <Spinner /> : <ArrowRightIcon size={15} />}
                  {file.name}
                </button>
              ))}
            </div>
            {result.note ? <p className="import-note">{result.note}</p> : null}
            <a className="import-open" href={result.url} target="_blank" rel="noreferrer">
              Открыть страницу проекта
            </a>
          </div>
        </div>
      ) : null}

      <p className="hint">
        Площадки часто закрывают файлы авторизацией. Если прямых ссылок нет — скачайте модель и перетащите
        файл в загрузчик выше.
      </p>
    </section>
  )
}
