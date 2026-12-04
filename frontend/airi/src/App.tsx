import { useLayoutEffect, useState } from 'react'
import History from './History'
import Scan from './Scan'
import Settings from './Settings'
import { mockMode } from './api'
import { applyPreferences, readPreferences, savePreferences, translate } from './preferences'
import type { Translate } from './preferences'
import './App.css'

const pages = [
  { id: 'scan', label: 'Проверка', title: 'Проверка выкладки' },
  { id: 'history', label: 'История', title: 'История сцен' },
  { id: 'settings', label: 'Настройки', title: 'Настройки' },
] as const

export default function App() {
  const [page, setPage] = useState<(typeof pages)[number]['id']>('scan')
  const [cameraOpen, setCameraOpen] = useState(false)
  const [preferences, setPreferences] = useState(readPreferences)
  const { language } = preferences
  const t: Translate = message => translate(language, message)

  useLayoutEffect(() => {
    applyPreferences(preferences)
    savePreferences(preferences)
  }, [preferences])

  useLayoutEffect(() => {
    const active = pages.find(item => item.id === page) ?? pages[0]
    document.title = 'AIRI · ' + translate(language, active.title)
  }, [language, page])

  return <>
    <header className="topbar">
      <div className="topbar-inner">
        <a className="brand" href="./" aria-label={t('AIRI, главная')}>
          <span className="brand-icon" aria-hidden="true">⌗</span>AIRI
        </a>
        <nav aria-label={t('Основное меню')}>
          {pages.map(item => <button key={item.id} disabled={item.id === 'history' && !mockMode} aria-current={page === item.id ? 'page' : undefined}
            onClick={() => { if (item.id !== 'scan') setCameraOpen(false); setPage(item.id) }}>{t(item.label)}</button>)}
        </nav>
      </div>
    </header>
    <main>
      {mockMode && <p className="mock-notice">{t('Тестовый режим · рамки и счётчики заданы заранее')}</p>}
      <div hidden={page !== 'scan'}><Scan t={t} language={language} cameraOpen={cameraOpen} setCameraOpen={setCameraOpen} /></div>
      {page === 'history' && <History t={t} language={language} />}
      {page === 'settings' && <Settings preferences={preferences} update={setPreferences} t={t} />}
    </main>
    {page === 'scan' && <footer className="bot-footer">
      <div className="bot-card">
        <span className="bot-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="currentColor">
            <path d="M21.3 4.1 3.2 11.2c-.9.4-.9.9-.2 1.1l4.6 1.5 10.8-6.9c.5-.3.9-.1.5.3l-8.8 8-.4 4.8c.4 0 .6-.2.9-.5l2.2-2.1 4.6 3.4c.8.4 1.3.2 1.5-.8L22 5c.2-.8-.3-1.2-.7-.9Z" />
          </svg>
        </span>
        <div className="bot-copy">
          <strong>{t('Удобнее в Telegram?')}</strong>
          <p>{t('Отправьте фото фруктов боту прямо в чате.')}</p>
        </div>
        <a className="secondary bot-link" href="https://t.me/FruitDetectorBot" target="_blank" rel="noopener noreferrer">
          {t('Открыть бота')}
        </a>
      </div>
    </footer>}
  </>
}
