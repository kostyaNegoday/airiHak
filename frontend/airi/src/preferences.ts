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
  'Что можно приготовить из {fruits}?': 'What can I cook with {fruits}?',
  'Сначала покажем блюда, для которых нужно докупить меньше всего.': 'Recipes that need the fewest extra ingredients come first.',
  'Узнайте больше о фруктах в своём рационе': 'Learn more about fruit in your diet',
  'Короткая анкета покажет дневной ориентир, примеры порций и витамины в разных фруктах.': 'A short survey shows a daily guideline, example portions and vitamins in different fruits.',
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
  "Что приготовить из того, что есть?": "What can I cook with what I have?",
  "Перечислите продукты, и мы подберём до пяти рецептов. Можно исключить ингредиенты.": "List what you have to find up to five recipes. You can also exclude ingredients.",
  "Какие продукты есть": "Ingredients on hand",
  "Что исключить": "Ingredients to exclude",
  "Например: рис, яйца, помидоры, яблоки": "For example: rice, eggs, tomatoes, apples",
  "Например: молочные продукты, орехи": "For example: dairy, nuts",
  "Подобрать рецепты": "Find recipes",
  "Проверьте названия исключений. Не удалось распознать": "Check the exclusions. Could not recognize",
  "Подходящих рецептов нет. Попробуйте добавить продукты или уточнить список исключений.": "No recipes match. Try adding ingredients or refining your exclusions.",
  "Подходящие рецепты": "Matching recipes",
  "Предыдущие рецепты": "Previous recipes",
  "Другие рецепты": "More recipes",
  "Все продукты есть": "You have everything",
  "Не хватает продуктов": "Missing ingredients",
  "Примерное КБЖУ на порцию": "Estimated nutrition per serving",
  "Ингредиенты": "Ingredients",
  "докупить": "to buy",
  "Как приготовить": "Preparation",
  "КБЖУ рассчитано приблизительно на одну порцию. Состав готовых продуктов сверяйте по этикетке.": "Nutrition is estimated for one serving. Check packaged ingredients against their labels.",
  "Белки": "Protein",
  "Жиры": "Fat",
  "Углеводы": "Carbs",
  'Автоматический отчёт для этой сцены недоступен.': 'The automatic report is unavailable for this scene.',
  'Примерное КБЖУ и внешний вид': 'Approximate nutrition and appearance',
  'Масса рассчитана по типичной съедобной порции USDA, а не измерена по фото. Размер плодов и состав различаются.': 'Weight is estimated from USDA typical edible portions, not measured from the photo. Fruit size and composition vary.',
  'Белки (Б), жиры (Ж), углеводы (У).': 'Protein (P), fat (F), carbohydrates (C).',
  'Внешний вид': 'Appearance',
  'Зелёная кожура': 'Green peel',
  'Жёлтая кожура': 'Yellow peel',
  'Похоже на гнилой плод: сильно потемневшая кожура': 'Looks rotten: severely darkened peel',
  'Сильное потемнение может указывать на порчу, но по фото нельзя подтвердить состояние мякоти и безопасность еды.': 'Severe darkening may indicate spoilage, but a photo cannot confirm the condition of the flesh or food safety.',
  'Внешний вид не определён': 'Appearance undetermined',
  'Цвет кожуры — видимый признак. Он не определяет спелость, порчу или пригодность в пищу.': 'Peel color is a visible feature. It does not determine ripeness, spoilage, or whether fruit is safe to eat.',

  'Уточнить виды для расчёта': 'Adjust fruit types for calculation',
  'Только для КБЖУ; распознавание не меняется.': 'Calories and macros only; detection stays unchanged.',
  'Выберите виды для расчёта': 'Select fruit types to calculate',

  'Состояние плодов · вручную': 'Fruit condition · manual notes',
  'Автоматическая оценка пока недоступна. Выберите плод и отметьте то, что видно на фото.': 'Automatic assessment is not available yet. Select a fruit and record what is visible in the photo.',
  'Плод на фото': 'Fruit in the photo',
  'Фрагмент фото': 'Photo crop',
  'Спелость · вручную': 'Ripeness · manual',
  'Видимые дефекты · вручную': 'Visible defects · manual',
  'Не указано': 'Not specified',
  'Незрелый': 'Unripe',
  'Спелый': 'Ripe',
  'Перезрелый': 'Overripe',
  'Без видимых следов': 'No visible marks',
  'Повреждение': 'Damaged',
  'Видимая плесень': 'Visible mold',
  'Признаки порчи': 'Visible spoilage',
  'Заметки описывают внешний вид и не определяют пригодность в пищу.': 'Notes describe appearance and do not determine whether the fruit is safe to eat.',
  'Заметки сохраняются только в этом браузере для этого плода; в JSON-экспорт не входят.': 'Notes are stored only in this browser for this fruit; they are not included in JSON exports.',
  'Браузер не сохранил заметки. Они доступны до закрытия сцены.': 'The browser could not save the notes. They remain available until this scene is closed.',

  'Примерное КБЖУ': 'Approximate calories and macros',
  'Введите общую съедобную массу каждого вида. Количество на фото не определяет массу.': 'Enter the total edible weight of each fruit type. Counts in the photo do not determine weight.',
  'Белки (Б), жиры (Ж), углеводы (У). Оценка по справочнику, состав плодов различается.': 'Protein (P), fat (F), carbohydrates (C). Reference estimate; individual fruit varies.',
  'съедобная масса, г': 'edible weight, g',
  'На 100 г': 'Per 100 g',
  'Введите число от 0 до 1 000 000 000 г.': 'Enter a number from 0 to 1,000,000,000 g.',
  'Масса не указана': 'Weight not entered',
  'Примерный итог': 'Approximate total',
  'Частичный итог — только введённая масса': 'Partial total — entered weights only',
  'Масса и справочник сохраняются только в этом браузере для этой сцены; в JSON-экспорт не входят.': 'Weights and reference data are stored only in this browser for this scene; they are not included in JSON exports.',
  'Браузер не сохранил массу. Расчёт доступен до закрытия сцены.': 'The browser could not save the weight. The calculation remains available until this scene is closed.',
  'ккал': 'kcal', 'г': 'g', 'Б': 'P', 'Ж': 'F', 'У': 'C',

  'Распознавание фруктов, главная': 'Fruit Detector, home',
  'Фрукты': 'Fruit Detector',
  'Основное меню': 'Main navigation',
  'Проверка': 'Check',
  'История': 'History',
  'Настройки': 'Settings',
  'Удобнее в Telegram?': 'Prefer Telegram?',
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
  'Выберите фото или сделайте снимок, чтобы посчитать фрукты.': 'Choose a photo or take one to count the fruit.',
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
  'Снимайте весь лоток при ровном освещении.': 'Photograph the whole tray in even light.',
  'Результат': 'Results',
  'Рамки': 'Boxes',
  'Распознавание в процессе': 'Detection in progress',
  'Сцена сохранена в истории': 'Scene saved to history',
  'Всего обнаружено': 'Total detected',
  'На фото не обнаружено целевых фруктов': 'No supported fruit detected',
  'Здесь появятся результаты распознавания': 'Detection results will appear here',
  'Сохраняем…': 'Saving…',
  'Сохранено': 'Saved',
  'Сохранить сцену': 'Save scene',
  'Груши пока не распознаются. История доступна в деморежиме.': 'Pears are not yet recognized. History is available in demo mode.',
  'Яблоки': 'Apples', 'Бананы': 'Bananas', 'Груши': 'Pears', 'Апельсины': 'Oranges',
  'Яблоко': 'Apple', 'Банан': 'Banana', 'Груша': 'Pear', 'Апельсин': 'Orange',
  'Не удалось загрузить фото сцены.': 'Could not load the scene photo.',
  'Фото выкладки фруктов': 'Photo of the fruit display',
  'Обнаруженные фрукты': 'Detected fruit',
  'История сцен': 'Scene history',
  'Открывайте сохранённые результаты и выгружайте выбранные сцены.': 'Open saved results and export selected scenes.',
  'Сохранённые сцены': 'Saved scenes',
  'Экспортируем…': 'Exporting…',
  'Скачать всю историю': 'Download full history',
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
