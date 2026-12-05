import { useEffect, useRef, useState } from 'react'
import type { Message, Translate } from './preferences'

function cameraError(error: unknown): Message {
  if (error instanceof DOMException) {
    if (error.name === 'NotAllowedError' || error.name === 'SecurityError') {
      return 'Доступ к камере запрещён. Проверьте разрешения браузера или выберите файл.'
    }
    if (error.name === 'NotFoundError') return 'Камера не найдена. Выберите файл.'
  }
  return 'Не удалось включить камеру. Проверьте, свободна ли она, или выберите файл.'
}

export default function Camera({ t, onCapture, onClose }: {
  t: Translate
  onCapture: (file: File) => void
  onClose: () => void
}) {
  const video = useRef<HTMLVideoElement>(null)
  const active = useRef(false)
  const [ready, setReady] = useState(false)
  const [capturing, setCapturing] = useState(false)
  const [error, setError] = useState<Message | null>(null)

  useEffect(() => {
    const preview = video.current
    let cancelled = false
    let stream: MediaStream | undefined
    active.current = true

    function unavailable() {
      if (cancelled) return
      setReady(false)
      setError('Не удалось включить камеру. Проверьте, свободна ли она, или выберите файл.')
    }

    async function start() {
      if (cancelled || !preview) return
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('Камера доступна через HTTPS или localhost. Можно выбрать готовое фото.')
        return
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' } } })
        if (cancelled) {
          stream.getTracks().forEach(track => track.stop())
          return
        }
        stream.getVideoTracks().forEach(track => track.addEventListener('ended', unavailable))
        preview.srcObject = stream
        await preview.play()
      } catch (reason) {
        stream?.getTracks().forEach(track => track.stop())
        if (!cancelled) {
          setReady(false)
          setError(cameraError(reason))
        }
      }
    }

    queueMicrotask(() => { void start() })
    return () => {
      cancelled = true
      active.current = false
      if (preview) preview.srcObject = null
      stream?.getTracks().forEach(track => {
        track.removeEventListener('ended', unavailable)
        track.stop()
      })
    }
  }, [])

  function capture() {
    const frame = video.current
    if (!frame?.videoWidth || !frame.videoHeight || !ready || capturing) return
    const scale = Math.min(1, 4096 / Math.max(frame.videoWidth, frame.videoHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(frame.videoWidth * scale))
    canvas.height = Math.max(1, Math.round(frame.videoHeight * scale))
    const context = canvas.getContext('2d')
    const captureError = 'Не удалось сделать снимок. Попробуйте ещё раз.'
    if (!context) {
      setError(captureError)
      return
    }
    setError(null)
    setCapturing(true)
    try {
      context.drawImage(frame, 0, 0, canvas.width, canvas.height)
      canvas.toBlob(blob => {
        if (!active.current) return
        setCapturing(false)
        if (!blob) {
          setError(captureError)
          return
        }
        onCapture(new File([blob], 'camera.jpg', { type: blob.type }))
      }, 'image/jpeg', 0.9)
    } catch {
      setCapturing(false)
      setError(captureError)
    }
  }

  return <div className="camera">
    <video ref={video} autoPlay muted playsInline aria-label={t('Предпросмотр камеры')}
      onPlaying={() => setReady(true)} onError={() => {
        setReady(false)
        setError('Не удалось включить камеру. Проверьте, свободна ли она, или выберите файл.')
      }} />
    {error ? <p className="error" role="alert">{t(error)}</p> :
      !ready && <p role="status">{t('Подключаем камеру…')}</p>}
    <div className="photo-actions">
      <button className="primary" disabled={!ready || capturing} onClick={capture}>
        {t(capturing ? 'Готовим снимок…' : 'Сделать снимок')}
      </button>
      <button className="secondary" onClick={onClose}>{t('Закрыть камеру')}</button>
    </div>
  </div>
}
