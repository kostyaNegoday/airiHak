import { useEffect, useState } from 'react'
import { api, errorMessage, imageUrl } from './api'
import type { Scene } from './api'
import { Counts, SceneImage } from './Result'
import FruitReport from './FruitReport'
import { translateError } from './preferences'
import type { Language, Translate } from './preferences'

const pageSize = 20
const dateOptions = {
  year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short',
} satisfies Intl.DateTimeFormatOptions

type HistoryPage = { items: Scene[]; total: number }

export default function History({ language, t }: { language: Language; t: Translate }) {
  const dateFormat = new Intl.DateTimeFormat(language === 'ru' ? 'ru-RU' : 'en', dateOptions)
  const [page, setPage] = useState(0)
  const [entries, setEntries] = useState<HistoryPage | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [openId, setOpenId] = useState<string | null>(null)
  const [detail, setDetail] = useState<Scene | null>(null)
  const [retry, setRetry] = useState(0)
  const [listError, setListError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [exportError, setExportError] = useState('')
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    void api.list(page * pageSize, pageSize, controller.signal).then(result => {
      if (!controller.signal.aborted) setEntries(result)
    }).catch(error => {
      if (!controller.signal.aborted) setListError(errorMessage(error))
    })
    return () => controller.abort()
  }, [page, retry])

  useEffect(() => {
    if (!openId) return
    const controller = new AbortController()
    void api.detail(openId, controller.signal).then(scene => {
      if (!controller.signal.aborted) setDetail(scene)
    }).catch(error => {
      if (!controller.signal.aborted) setDetailError(errorMessage(error))
    })
    return () => controller.abort()
  }, [openId])

  function showScene(id: string | null) {
    if (openId === id) return
    setDetail(null)
    setDetailError('')
    setOpenId(id)
  }

  function goToPage(index: number) {
    setEntries(null)
    setListError('')
    setPage(index)
  }

  async function download(all = false) {
    if ((!all && !selected.length) || exporting) return
    setExportError('')
    setExporting(true)
    try {
      await api.download(all ? undefined : selected)
    } catch (error) {
      setExportError(errorMessage(error))
    } finally {
      setExporting(false)
    }
  }

  return <>
    <header className="page-title"><h1>{t('История сцен')}</h1><p>{t('Открывайте сохранённые результаты и выгружайте выбранные сцены.')}</p></header>
    <section className="panel history" aria-labelledby="history-heading">
      <div className="panel-heading">
        <h2 id="history-heading">{t('Сохранённые сцены')}</h2>
        <div className="photo-actions">
          <button className="secondary" disabled={!entries?.total || exporting} onClick={() => void download(true)}>
            {t('Скачать всю историю')}
          </button>
          <button className="primary" disabled={!selected.length || exporting} onClick={() => void download()}>
            {exporting ? t('Экспортируем…') : `${t('Экспорт JSON')}${selected.length ? ` · ${selected.length}` : ''}`}
          </button>
        </div>
      </div>
      {exportError && <p className="error" role="alert">{translateError(language, exportError)}</p>}
      {listError ? <>
        <p className="error" role="alert">{translateError(language, listError)}</p>
        <button className="secondary" onClick={() => { setListError(''); setRetry(value => value + 1) }}>{t('Повторить')}</button>
      </> : !entries ? <p role="status">{t('Загружаем историю…')}</p> :
        !entries.total ? <p>{t('Пока нет сохранённых сцен.')}</p> :
        <>
          <ul className="scene-list">
            {entries.items.map((scene, index) => {
              const date = dateFormat.format(new Date(scene.saved_at ?? scene.created_at))
              const label = `№${page * pageSize + index + 1} · ${date}`
              return <li key={scene.id}>
                <input type="checkbox" checked={selected.includes(scene.id)} aria-label={`${t('Выбрать')}: ${label}`}
                  onChange={event => {
                    const checked = event.currentTarget.checked
                    setSelected(ids => checked ? [...ids, scene.id] : ids.filter(id => id !== scene.id))
                  }} />
                <img src={imageUrl(scene.image.url)} alt="" loading="lazy" />
                <div><strong>{date}</strong><p>{t('Обнаружено')} · {scene.detections.length}</p></div>
                <button className="secondary" aria-expanded={openId === scene.id} aria-label={`${t(openId === scene.id ? 'Закрыть' : 'Открыть')}: ${label}`}
                  onClick={() => showScene(openId === scene.id ? null : scene.id)}>
                  {t(openId === scene.id ? 'Закрыть' : 'Открыть')}
                </button>
              </li>
            })}
          </ul>
          {(page > 0 || entries.total > pageSize) && <div className="pagination">
            <button className="secondary" disabled={page === 0} onClick={() => goToPage(page - 1)}>{t('Назад')}</button>
            <span>{page + 1} / {Math.max(1, Math.ceil(entries.total / pageSize))}</span>
            <button className="secondary" disabled={(page + 1) * pageSize >= entries.total} onClick={() => goToPage(page + 1)}>{t('Далее')}</button>
          </div>}
        </>}
    </section>
    {openId && <section className="panel details" aria-labelledby="details-heading">
      <div className="panel-heading"><h2 id="details-heading">{t('Детали сцены')}</h2></div>
      {detailError ? <p className="error" role="alert">{translateError(language, detailError)}</p> : detail ?
        <div className="workspace"><SceneImage t={t} key={detail.id} scene={detail} /><div><Counts t={t} scene={detail} /><FruitReport scene={detail} language={language} t={t} /></div></div> :
        <p role="status">{t('Загружаем сцену…')}</p>}
    </section>}
  </>
}
