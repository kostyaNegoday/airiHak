import { useState } from 'react'
import { fruits, imageUrl, mockMode } from './api'
import type { Scene } from './api'
import type { Translate } from './preferences'

const stickers = {
  apple: { emoji: '🍎', file: '391/red-apple_1f34e.png' },
  banana: { emoji: '🍌', file: '391/banana_1f34c.png' },
  pear: { emoji: '🍐', file: '419/pear_1f350.png' },
  orange: { emoji: '🍊', file: '391/tangerine_1f34a.png' },
} as const

function FruitSticker({ fruit }: { fruit: keyof typeof stickers }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const { emoji, file } = stickers[fruit]

  return <span className="fruit-sticker" data-fruit={fruit} aria-hidden="true">
    {status !== 'ready' && <span>{emoji}</span>}
    {status !== 'failed' && <img src={`https://em-content.zobj.net/source/apple/${file}`} alt=""
      referrerPolicy="no-referrer" style={{ visibility: status === 'ready' ? 'visible' : 'hidden' }}
      onLoad={() => setStatus('ready')} onError={() => setStatus('failed')} />}
  </span>
}

export function Counts({ scene, t }: { scene: Scene | null; t: Translate }) {
  return <dl className="counts">
    {fruits.map(fruit => <div key={fruit.key} className="count">
      <dt><FruitSticker fruit={fruit.key} />{t(fruit.label)}</dt>
      <dd>{scene && (mockMode || fruit.key !== 'pear') ? scene.counts[fruit.key] : '—'}</dd>
    </div>)}
  </dl>
}

export function SceneImage({ scene, t }: { scene: Scene; t: Translate }) {
  const [failed, setFailed] = useState(false)
  const { width, height, url } = scene.image
  const labelScale = (Math.max(width / 1.65, height) / 400)
  const labelHeight = 24 * labelScale

  if (failed) return <p className="error" role="alert">{t('Не удалось загрузить фото сцены.')}</p>

  return <div className="scene-image">
    <img src={imageUrl(url)} alt={t('Фото выкладки фруктов')} width={width} height={height} onError={() => setFailed(true)} />
    <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      {scene.detections.map(detection => {
        const [x1, y1, x2, y2] = detection.bbox_xyxy
        const fruit = fruits[detection.class_id]
        const labelWidth = Math.min(140 * labelScale, width)
        const labelX = Math.min(x1, width - labelWidth)
        const labelY = Math.max(0, y1 - labelHeight)
        return <g key={detection.id}>
          <rect x={x1} y={y1} width={x2 - x1} height={y2 - y1}
            fill="none" stroke={fruit.color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
          <rect x={labelX} y={labelY} width={labelWidth} height={labelHeight} rx={4 * labelScale} fill={fruit.color} />
          <text x={labelX + 6 * labelScale} y={labelY + 16 * labelScale} fontSize={13 * labelScale} fill="#101712">
            {t(fruit.singular)} {Math.round(detection.confidence * 100)}%
          </text>
        </g>
      })}
    </svg>
    <ul className="sr-only" aria-label={t('Обнаруженные фрукты')}>
      {scene.detections.map(item => <li key={item.id}>
        {t(fruits[item.class_id].singular)} {Math.round(item.confidence * 100)}%
      </li>)}
    </ul>
  </div>
}
