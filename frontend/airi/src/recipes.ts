type Localized = readonly [ru: string, en: string]
type Nutrition = readonly [kcal: number, protein: number, fat: number, carbs: number]

function ingredient(name: Localized, macros: Nutrition, aliases: string) {
  return { name, macros, pattern: new RegExp(`(?:^|[^\\p{L}])(?:${aliases})(?=$|[^\\p{L}])`, 'iu') }
}

// Rounded reference values per 100 g of edible ingredient, in the stated form.
export const ingredients = {
  apple: ingredient(['Яблоко', 'Apple'], [52, .3, .2, 13.8], 'яблок\\p{L}*|яблоч\\p{L}*|apples?'),
  banana: ingredient(['Банан', 'Banana'], [89, 1.1, .3, 22.8], 'банан\\p{L}*|bananas?'),
  pear: ingredient(['Груша', 'Pear'], [57, .4, .1, 15.2], 'груш\\p{L}*|pears?'),
  orange: ingredient(['Апельсин', 'Orange'], [47, .9, .1, 11.8], 'апельсин\\p{L}*|oranges?|цитрус\\p{L}*|citrus'),
  oats: ingredient(['Овсяные хлопья', 'Rolled oats'], [379, 13.2, 6.5, 67.7], 'овсян\\p{L}*|овес|овса|овсом|геркулес\\p{L}*|oats?|oatmeal'),
  yogurt: ingredient(['Греческий йогурт 2%', 'Plain Greek yogurt, 2%'], [73, 10, 1.9, 3.9], 'йогурт\\p{L}*|yogh?urts?'),
  cinnamon: ingredient(['Корица', 'Cinnamon'], [247, 4, 1.2, 80.6], 'кориц\\p{L}*|cinnamon'),
  egg: ingredient(['Яйцо', 'Egg'], [143, 12.6, 9.5, .7], 'яйц\\p{L}*|яиц|яичн\\p{L}*|eggs?'),
  tomato: ingredient(['Помидор', 'Tomato'], [18, .9, .2, 3.9], 'помидор\\p{L}*|томат\\p{L}*|tomato(?:es)?'),
  rice: ingredient(['Рис варёный', 'Cooked white rice'], [130, 2.7, .3, 28.2], 'рис(?:а|ом|у)?|rice'),
  bread: ingredient(['Цельнозерновой хлеб', 'Whole-wheat bread'], [252, 12.5, 3.5, 42.7], 'хлеб\\p{L}*|тост\\p{L}*|bread|toast'),
  potato: ingredient(['Картофель', 'Potato'], [77, 2.1, .1, 17.5], 'картоф\\p{L}*|картош\\p{L}*|potato(?:es)?'),
  oil: ingredient(['Оливковое масло', 'Olive oil'], [884, 0, 100, 0], 'оливков[оеаым]{2,3} масл[оа]|масл[оа] оливков[оеаым]{2,3}|olive oil'),
  chickpeas: ingredient(['Нут варёный', 'Cooked chickpeas'], [164, 8.9, 2.6, 27.4], 'нут(?:а|ом|у)?|chickpeas?|garbanzo(?:s)?'),
  cucumber: ingredient(['Огурец', 'Cucumber'], [15, .7, .1, 3.6], 'огур\\p{L}*|cucumbers?'),
  chicken: ingredient(['Куриная грудка, сырая', 'Raw chicken breast'], [120, 22.5, 2.6, 0], 'куриц\\p{L}*|курин\\p{L}*|курятин\\p{L}*|chicken|poultry|птиц\\p{L}*'),
}

export type Ingredient = keyof typeof ingredients
type Recipe = {
  title: Localized
  steps: Localized
  portions: ReadonlyArray<readonly [Ingredient, grams: number]>
}

export const recipes: readonly Recipe[] = [
  { title: ['Овсянка с яблоком', 'Apple oatmeal'], portions: [['oats', 50], ['apple', 130], ['cinnamon', 1]],
    steps: ['Сварите хлопья на воде. Вмешайте часть нарезанного яблока, остальным украсьте кашу. Добавьте корицу.', 'Cook the oats in water. Stir in some diced apple, top with the rest and add cinnamon.'] },
  { title: ['Банановый смузи', 'Banana smoothie'], portions: [['banana', 120], ['yogurt', 150]],
    steps: ['Взбейте охлаждённый йогурт с бананом до однородности. При желании разбавьте водой.', 'Blend chilled yogurt and banana until smooth. Thin with water to taste.'] },
  { title: ['Парфе с грушей и бананом', 'Pear and banana parfait'], portions: [['pear', 120], ['banana', 80], ['yogurt', 150]],
    steps: ['Нарежьте грушу и банан. Выложите фрукты и йогурт слоями в стакан.', 'Dice the pear and banana. Layer the fruit and yogurt in a glass.'] },
  { title: ['Фруктовый салат с апельсином', 'Orange, apple and pear salad'], portions: [['orange', 130], ['apple', 100], ['pear', 100]],
    steps: ['Нарежьте фрукты, перемешайте и полейте соком, выделившимся при нарезке апельсина.', 'Dice the fruit, toss and dress with the juice released while cutting the orange.'] },
  { title: ['Печёное яблоко с овсяной крошкой', 'Baked apple with oat crumble'], portions: [['apple', 180], ['oats', 30], ['cinnamon', 1]],
    steps: ['Разрежьте яблоко, удалите сердцевину. Смешайте хлопья и корицу с ложкой воды, наполните половинки и запекайте 20–25 минут при 180 °C.', 'Halve and core the apple. Mix oats and cinnamon with a splash of water, fill the halves and bake at 180°C for 20–25 minutes.'] },
  { title: ['Банановые оладьи', 'Banana oat pancakes'], portions: [['banana', 100], ['egg', 50], ['oats', 35], ['oil', 5]],
    steps: ['Разомните банан, смешайте с яйцом и измельчёнными хлопьями. Жарьте небольшие оладьи на масле с обеих сторон до готовности.', 'Mash the banana and mix with egg and ground oats. Fry small pancakes in the oil on both sides until cooked through.'] },
  { title: ['Йогурт с апельсином', 'Orange yogurt bowl'], portions: [['orange', 140], ['yogurt', 160], ['cinnamon', 1]],
    steps: ['Очистите апельсин, нарежьте дольки и выложите их на йогурт. Посыпьте корицей.', 'Peel and chop the orange. Spoon it over the yogurt and sprinkle with cinnamon.'] },
  { title: ['Овсянка с тёплой грушей', 'Warm pear oatmeal'], portions: [['pear', 150], ['oats', 50], ['cinnamon', 1]],
    steps: ['Потушите грушу с небольшим количеством воды и корицей. Выложите поверх овсянки, сваренной на воде.', 'Simmer sliced pear with a splash of water and cinnamon, then spoon over oats cooked in water.'] },
  { title: ['Яйца с томатами на сковороде', 'Skillet eggs with tomatoes'], portions: [['egg', 100], ['tomato', 200], ['oil', 7]],
    steps: ['Потушите нарезанные томаты в масле до густоты. Сделайте два углубления, разбейте в них яйца и готовьте под крышкой до готовности.', 'Simmer diced tomatoes in oil until thick. Make two wells, crack the eggs into them and cover until cooked.'] },
  { title: ['Рис с яйцом и томатами', 'Tomato egg fried rice'], portions: [['rice', 170], ['egg', 50], ['tomato', 110], ['oil', 6]],
    steps: ['На масле приготовьте яичную болтунью. Добавьте томаты и готовый рис, перемешайте и хорошо прогрейте.', 'Scramble the egg in oil. Add diced tomato and cooked rice, toss and heat through.'] },
  { title: ['Тосты с помидорами', 'Tomato toast'], portions: [['bread', 80], ['tomato', 150], ['oil', 8]],
    steps: ['Подсушите хлеб. Нарежьте помидоры, смешайте с маслом и выложите на тосты перед подачей.', 'Toast the bread. Dice the tomato, toss with oil and spoon over the toast just before serving.'] },
  { title: ['Картофель с яйцами на сковороде', 'Potato and egg skillet'], portions: [['potato', 200], ['egg', 100], ['oil', 8]],
    steps: ['Нарежьте картофель мелкими кубиками и обжарьте под крышкой до мягкости. Вмешайте яйца и готовьте, пока они не схватятся.', 'Dice and pan-fry the potatoes, covered, until tender. Stir in eggs and cook until set.'] },
  { title: ['Хрустящие картофельные дольки', 'Crispy potato wedges'], portions: [['potato', 250], ['oil', 12]],
    steps: ['Нарежьте картофель дольками, перемешайте с маслом. Запекайте при 220 °C около 30 минут, перевернув один раз.', 'Cut the potatoes into wedges and toss with oil. Roast at 220°C for about 30 minutes, turning once.'] },
  { title: ['Салат с нутом и огурцом', 'Chickpea and cucumber salad'], portions: [['chickpeas', 140], ['tomato', 120], ['cucumber', 100], ['oil', 8]],
    steps: ['Смешайте готовый нут с нарезанными помидором и огурцом. Заправьте оливковым маслом.', 'Toss cooked chickpeas with diced tomato and cucumber. Dress with olive oil.'] },
  { title: ['Куриная грудка с картофелем', 'Roasted chicken and potatoes'], portions: [['chicken', 160], ['potato', 220], ['oil', 10]],
    steps: ['Перемешайте картофель с маслом. Запекайте с грудкой при 200 °C до мягкости картофеля и 74 °C внутри курицы.', 'Toss potatoes with oil. Roast with the chicken at 200°C until the potatoes are tender and the chicken reaches 74°C inside.'] },
  { title: ['Боул с рисом, нутом и томатами', 'Rice, chickpea and tomato bowl'], portions: [['rice', 150], ['chickpeas', 130], ['tomato', 130], ['oil', 8]],
    steps: ['Потушите помидоры в масле, добавьте готовый нут и прогрейте. Подавайте поверх варёного риса.', 'Simmer tomatoes in oil, add cooked chickpeas and heat through. Serve over cooked rice.'] },
]

const groups: Array<[RegExp, Ingredient[]]> = [
  [/^(?:молочн\p{L}*(?: продукты)?|молоко|молока|лактоза|dairy|milk|lactose)$/iu, ['yogurt']],
  [/^(?:пшеница|пшеницу|глютен\p{L}*|gluten|wheat)$/iu, ['bread', 'oats']],
  [/^(?:бобов\p{L}*|legumes?|beans?)$/iu, ['chickpeas']],
  [/^(?:мясо|meat)$/iu, ['chicken']],
  [/^(?:масл[оа]|растительное масло|oils?|cooking oil|vegetable oil)$/iu, ['oil']],
  [/^(?:сливочное масло|сливочного масла|butter)$/iu, []],
  [/^(?:специ\p{L}*|пряност\p{L}*|spices?)$/iu, ['cinnamon']],
  [/^(?:сахар\p{L}*|sugar|added sugar)$/iu, []],
  [/^(?:фрукты|фруктов|fruit|fruits)$/iu, ['apple', 'banana', 'pear', 'orange']],
  [/^(?:овощи|овощей|vegetables?)$/iu, ['tomato', 'cucumber', 'potato']],
  [/^(?:орех\p{L}*|арахис\p{L}*|фундук\p{L}*|миндал\p{L}*|nuts?|peanuts?|almonds?|hazelnuts?|рыб\p{L}*|рыбопродукт\p{L}*|морепродукт\p{L}*|fish|seafood|soy|соя|соевые продукты|соль|соли|salt|перец|pepper)$/iu, []],
]
const entries = Object.entries(ingredients) as Array<[Ingredient, (typeof ingredients)[Ingredient]]>
const normalize = (value: string) => value.toLowerCase().replaceAll('ё', 'е').trim()

export function matchRecipes(availableText: string, excludedText: string, detectedIngredients: readonly Ingredient[] = []) {
  const detected = new Set(detectedIngredients)
  const available = new Set(entries.filter(([, item]) => item.pattern.test(normalize(availableText))).map(([id]) => id))
  detected.forEach(id => available.add(id))
  const excluded = new Set<Ingredient>()
  const unknown: string[] = []
  for (const raw of excludedText.split(/[,;\n]+|\s+(?:и|and)\s+/iu)) {
    const term = normalize(raw).replace(/^(?:без|no|without)\s+/u, '').trim()
    if (!term) continue
    const words = term.split(/\s+/u)
    const exactGroups = groups.filter(([pattern]) => pattern.test(term))
    const matchingGroups = exactGroups.length ? exactGroups : groups.filter(([pattern]) => words.some(word => pattern.test(word)))
    const ids = entries.filter(([, item]) => item.pattern.test(term)).map(([id]) => id)
    if (!matchingGroups.length && !ids.length) unknown.push(raw.trim())
    for (const [, group] of matchingGroups) group.forEach(id => excluded.add(id))
    ids.forEach(id => excluded.add(id))
  }

  const matches = recipes.map((recipe, index) => {
    const matched = recipe.portions.filter(([id]) => available.has(id)).length
    const photographed = recipe.portions.filter(([id]) => detected.has(id)).length
    return { recipe, index, matched, photographed, missing: recipe.portions.length - matched }
  }).filter(({ recipe, matched, photographed }) => matched > 0 && (detected.size === 0 || [...detected].every(id => recipe.portions.some(([recipeId]) => recipeId === id)))
    && recipe.portions.every(([id]) => !excluded.has(id)))
    .sort((a, b) => a.missing - b.missing || b.photographed - a.photographed || b.matched - a.matched || a.index - b.index)
  return { matches, unknown, available }
}

export function portionNutrition(recipe: Recipe) {
  return recipe.portions.reduce((total, [id, grams]) => {
    ingredients[id].macros.forEach((value, index) => { total[index] += value * grams / 100 })
    return total
  }, [0, 0, 0, 0])
}
