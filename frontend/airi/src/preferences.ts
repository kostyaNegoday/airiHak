export type Language = 'ru' | 'en'
export type Preferences = {
  language: Language
  theme: 'light' | 'dark'
  interfaceSize: 'small' | 'standard' | 'large'
}

const key = 'airi.preferences'
const defaults: Preferences = { language: 'ru', theme: 'light', interfaceSize: 'standard' }

export function readPreferences(): Preferences {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? '{}')
    const previousSize = saved?.textSize === 'small' || saved?.textSize === 'large'
      ? saved.textSize
      : saved?.layoutSize === 'compact' ? 'small' : saved?.layoutSize === 'roomy' ? 'large' : 'standard'
    const size = saved?.interfaceSize ?? previousSize
    return {
      language: saved?.language === 'en' ? 'en' : defaults.language,
      theme: saved?.theme === 'dark' ? 'dark' : defaults.theme,
      interfaceSize: size === 'small' || size === 'large' ? size : defaults.interfaceSize,
    }
  } catch {
    return defaults
  }
}

export function applyPreferences(preferences: Preferences) {
  const root = document.documentElement
  root.lang = preferences.language
  root.dataset.theme = preferences.theme
  root.dataset.interfaceSize = preferences.interfaceSize
}

export function savePreferences(preferences: Preferences) {
  try {
    localStorage.setItem(key, JSON.stringify(preferences))
  } catch {
    // The active session still uses the selected settings.
  }
}

const english = {
  'Фрукты на каждый день': 'Fruit in your daily diet',
  'Заполните анкету, чтобы узнать ориентир по фруктам и овощам и сравнить витамины во фруктах.': 'Fill in the survey to see a daily fruit and vegetable guideline and compare vitamins in fruit.',
  'Заполнить анкету': 'Fill in survey',
  'Свернуть анкету': 'Collapse survey',
  'Развернуть анкету': 'Expand survey',
  'Пример порций фруктов на день': 'Example daily fruit portions',
  'Вариант на две взрослые порции. Выбирайте привычные фрукты, которые переносите, и добавляйте овощи в течение дня.': 'An example with two adult portions. Choose fruits you already tolerate and add vegetables throughout the day.',
  'Дневная сводка фруктов': 'Daily fruit summary',
  'Сюда автоматически попадают результаты распознавания за сегодня.': 'Today’s detection results appear here automatically.',
  'Всего на фото': 'Total in photos',
  'Сегодня пока нет распознанных фото.': 'No photos processed today yet.',
  'Учтённые фото': 'Photos in the summary',
  'Убрать из сводки': 'Remove from summary',
  'Сколько ещё по плану': 'Remaining on your plan',
  'Остаток рассчитан по фруктам на фото. Их вес оценён по справочным порциям FDA, поэтому считайте его приблизительным. Уберите из сводки повторы и фото того, что вы не съели.': 'The remainder is based on fruit in your photos. Its weight is estimated using FDA serving sizes. Remove duplicates and photos of anything you did not eat.',
  'г': 'g',
  'шт.': 'pcs',
  'Возраст, лет': 'Age, years',
  'Пол': 'Sex',
  'Выберите вариант': 'Select an option',
  'Женский': 'Female',
  'Мужской': 'Male',
  'Не указывать': 'Prefer not to say',
  'Рост, см': 'Height, cm',
  'Вес, кг': 'Weight, kg',
  'Пищевые аллергии': 'Food allergies',
  'Отметьте фрукты, которые вам нельзя. Если таких нет, оставьте поля пустыми.': 'Select any fruit you need to avoid. Leave the boxes empty if none apply.',
  'Другие пищевые аллергии (необязательно)': 'Other food allergies (optional)',
  'Для ориентира ВОЗ используется возраст, а для списка фруктов — аллергии. Пол, рост и вес не меняют этот ориентир. Данные остаются на этой странице.': 'The WHO guideline uses age, and the fruit list uses your allergies. Sex, height and weight do not change this guideline. Your answers stay on this page.',
  'Показать рекомендации': 'Show recommendations',
  'Рекомендации и витамины': 'Guidelines and vitamins',
  'г фруктов и овощей в день': 'g of fruit and vegetables a day',
  'Ориентир ВОЗ для вашей возрастной группы. Это общий объём фруктов и овощей вместе.': 'WHO guideline for your age group. This is the combined amount of fruit and vegetables.',
  'Для детей младше 2 лет этот ориентир не применяется. Порции и продукты лучше обсудить с педиатром.': 'This guideline does not apply to children under 2. Discuss suitable foods and portions with a pediatrician.',
  'Для ребёнка размер порции зависит от возраста и аппетита. Ориентир выше относится к общему объёму фруктов и овощей.': 'A child’s portion depends on age and appetite. The guideline above is for fruit and vegetables combined.',
  'Некоторые витамины в сырых фруктах': 'Selected vitamins in raw fruit',
  'По указанным ограничениям в списке не осталось вариантов.': 'None of the fruit in this list match the restrictions entered.',
  'Вы указали другие аллергии. Анкета не может проверить их совместимость с фруктами, поэтому варианты не предлагаются.': 'You listed other allergies. This survey cannot check which fruits are suitable, so it does not suggest any.',
  'Фрукты дают часть нужных витаминов. Чтобы получать остальные, нужен разнообразный рацион.': 'Fruit contributes some of the vitamins you need. A varied diet supplies the rest.',
  'Сбросить анкету': 'Reset survey',
  'ВОЗ · Суточный ориентир': 'WHO · Daily guideline',
  'NHS · Размер порции': 'NHS · Portion sizes',
  'FDA · Состав фруктов': 'FDA · Fruit nutrition',
  'USDA · Состав яблока': 'USDA · Apple nutrition',
  'USDA · Состав груши': 'USDA · Pear nutrition',
  'FAO · Состав апельсина': 'FAO · Orange nutrition',
  'NIH · Витамин B6': 'NIH · Vitamin B6',
  'AIRI, главная': 'AIRI, home',
  'Основное меню': 'Main navigation',
  'Проверка': 'Check',
  'История': 'History',
  'Настройки': 'Settings',
  'Удобнее в Telegram?': 'Prefer Telegram?',
  'Отправьте фото фруктов боту прямо в чате.': 'Send a fruit photo to the bot right in the chat.',
  'Открыть бота': 'Open bot',
  'Тестовый режим · рамки и счётчики заданы заранее': 'Test mode · boxes and counts are preset',
  'Настройте внешний вид приложения.': 'Adjust the appearance of the app.',
  'Тема': 'Theme',
  'Светлая': 'Light',
  'Тёмная': 'Dark',
  'Язык': 'Language',
  'Мелкий': 'Small',
  'Обычный': 'Standard',
  'Крупный': 'Large',
  'Масштаб интерфейса': 'Interface scale',
  'Меняет размер текста, кнопок и карточек.': 'Adjusts text, buttons and cards together.',
  'Проверка выкладки': 'Produce check',
  'Загрузите фото, чтобы посчитать видимые фрукты.': 'Upload a photo to count the visible fruit.',
  'Фото выкладки': 'Display photo',
  'Заменить фото': 'Replace photo',
  'Обрабатываем фото…': 'Processing photo…',
  'Перетащите фото сюда': 'Drop a photo here',
  'JPEG или PNG · до 15 МиБ': 'JPEG or PNG · up to 15 MiB',
  'Выбрать файл': 'Choose file',
  'Открыть камеру': 'Open camera',
  'Закрыть камеру': 'Close camera',
  'Подключаем камеру…': 'Connecting to the camera…',
  'Предпросмотр камеры': 'Camera preview',
  'Сделать снимок': 'Take photo',
  'Готовим снимок…': 'Preparing photo…',
  'Доступ к камере запрещён. Проверьте разрешения браузера или выберите файл.': 'Camera access was denied. Check browser permissions or choose a file.',
  'Камера не найдена. Выберите файл.': 'No camera was found. Choose a file.',
  'Не удалось включить камеру. Проверьте, свободна ли она, или выберите файл.': 'Could not start the camera. Check if it is in use, or choose a file.',
  'Камера доступна через HTTPS или localhost. Можно выбрать готовое фото.': 'Camera access requires HTTPS or localhost. You can choose an existing photo.',
  'Не удалось сделать снимок. Попробуйте ещё раз.': 'Could not take the photo. Try again.',
  'Весь лоток в кадре': 'Capture the full tray',
  'Снимайте при ровном освещении.': 'Use even lighting.',
  'Разложите фрукты так, чтобы их было видно.': 'Keep the fruit visible in the frame.',
  'Результат': 'Results',
  'Распознавание в процессе': 'Detection in progress',
  'Сцена сохранена в истории': 'Scene saved to history',
  'Всего обнаружено': 'Total detected',
  'На фото не обнаружено целевых фруктов': 'No supported fruit detected',
  'Здесь появятся результаты распознавания': 'Detection results will appear here',
  'Сохраняем…': 'Saving…',
  'Сохранено': 'Saved',
  'Сохранить сцену': 'Save scene',
  'Яблоки': 'Apples', 'Бананы': 'Bananas', 'Груши': 'Pears', 'Апельсины': 'Oranges',
  'Яблоко': 'Apple', 'Банан': 'Banana', 'Груша': 'Pear', 'Апельсин': 'Orange',
  'Не удалось загрузить фото сцены.': 'Could not load the scene photo.',
  'Фото выкладки фруктов': 'Photo of the fruit display',
  'Обнаруженные фрукты': 'Detected fruit',
  'История сцен': 'Scene history',
  'Открывайте сохранённые результаты и выгружайте выбранные сцены.': 'Open saved results and export selected scenes.',
  'Сохранённые сцены': 'Saved scenes',
  'Экспортируем…': 'Exporting…',
  'Экспорт JSON': 'Export JSON',
  'Повторить': 'Try again',
  'Загружаем историю…': 'Loading history…',
  'Пока нет сохранённых сцен.': 'No saved scenes yet.',
  'Выбрать': 'Select',
  'Открыть': 'Open',
  'Закрыть': 'Close',
  'Обнаружено': 'Detected',
  'Назад': 'Previous',
  'Далее': 'Next',
  'Детали сцены': 'Scene details',
  'Загружаем сцену…': 'Loading scene…',
  'Выберите изображение в формате JPEG или PNG.': 'Choose a JPEG or PNG image.',
  'Размер файла превышает 15 МиБ.': 'The file exceeds 15 MiB.',
  'Файл пуст. Выберите другое фото.': 'The file is empty. Choose another photo.',
  'Не удалось прочитать изображение. Выберите другой файл.': 'Could not read the image. Choose a different file.',
  'Поддерживаются только файлы JPEG и PNG.': 'Only JPEG and PNG files are supported.',
  'Фото превышает лимит в 15 МиБ или 25 мегапикселей.': 'The photo exceeds 15 MiB or 25 megapixels.',
  'Модель пока недоступна. Повторите попытку позже.': 'The model is unavailable. Try again later.',
  'Хранилище недоступно. Повторите попытку позже.': 'Storage is unavailable. Try again later.',
  'Запись не найдена. Обновите историю.': 'Scene not found. Refresh the history.',
  'Не удалось подключиться к серверу. Повторите попытку позже.': 'Could not connect to the server. Try again later.',
  'Сервис временно недоступен. Повторите попытку позже.': 'The service is temporarily unavailable. Try again later.',
  'Сервер отклонил запрос.': 'The server rejected the request.',
  'Сервер вернул неожиданный ответ. Проверьте подключение к API.': 'The server returned an unexpected response. Check the API connection.',
  'Произошла ошибка. Повторите попытку.': 'Something went wrong. Try again.',
  'Не удалось прочитать файл.': 'Could not read the file.',
  'Не удалось прочитать изображение.': 'Could not read the image.',
  'Тестовый ответ: модель временно недоступна.': 'Test response: the model is temporarily unavailable.',
  'Запись не найдена.': 'Scene not found.',
  'Выберите сохранённые сцены.': 'Select saved scenes.',
} satisfies Record<string, string>

export type Message = keyof typeof english
export type Translate = (message: Message) => string

export function translate(language: Language, message: Message) {
  return language === 'en' ? english[message] : message
}

export function translateError(language: Language, message: string) {
  if (Object.hasOwn(english, message)) return translate(language, message as Message)
  return message ? translate(language, 'Произошла ошибка. Повторите попытку.') : ''
}
