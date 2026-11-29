export const supportedLocales = ['en', 'zh', 'fr', 'es'] as const

export type Locale = (typeof supportedLocales)[number]
export type TranslationValues = Record<string, string | number>

const localeTags: Record<Locale, string> = {
  en: 'en-US',
  zh: 'zh-CN',
  fr: 'fr-FR',
  es: 'es-ES',
}

export const languageNames: Record<Locale, string> = {
  en: 'English',
  zh: '中文',
  fr: 'Français',
  es: 'Español',
}

const english = {
  'brand.name': 'Pantry Manager',
  'nav.primary': 'Primary navigation',
  'nav.home': 'Home',
  'nav.plans': 'Plans',
  'nav.account': 'Account',
  'error.openInTelegram.title': 'Open Pantry Manager in Telegram',
  'error.loadAccount': 'Your account did not load. Try again.',
  'error.tryAgain': 'Try again',
  'error.botUnavailable': 'The chat link is unavailable. Try again later.',
  'error.checkout': 'Payment did not open. Try again.',
  'error.cancel': 'Could not cancel renewal. Please try again.',
  'error.save': 'Could not save. Try again.',
  'loading.preparing': 'Opening your account…',
  'common.close': 'Close',
  'home.greeting.morning': 'Good morning, {name}',
  'home.greeting.afternoon': 'Good afternoon, {name}',
  'home.greeting.evening': 'Good evening, {name}',
  'home.running': 'Your household is running smoothly.',
  'plan.free': 'Free',
  'plan.family': 'Family',
  'plan.freePlan': 'Free plan',
  'plan.familyPlan': 'Family plan',
  'plan.unlimitedPlan': 'Unlimited plan',
  'home.viewPlans': 'View plans',
  'usage.receipts': 'Receipts',
  'usage.actions': 'AI actions',
  'usage.usedOf': '{used} of {limit} used',
  'usage.ariaUsedOf': '{label}: {used} of {limit} used',
  'usage.unlimited': 'unlimited',
  'usage.ariaUnlimited': '{label}: {used} used, unlimited',
  'usage.resets': 'Limits reset on {date}',
  'home.myHousehold': 'My household',
  'home.manage': 'See members',
  'home.quickAccess': 'Quick access',
  'shortcut.pantry': 'Pantry',
  'shortcut.cook': 'Find recipes',
  'shortcut.plan': 'Meal plan',
  'shortcut.shopping': 'Shopping list',
  'shortcut.favorites': 'Saved recipes',
  'shortcut.preferences': 'Food preferences',
  'shortcut.stats': 'Pantry stats',
  'count.receipt.one': '{count} receipt',
  'count.receipt.many': '{count} receipts',
  'count.action.one': '{count} AI action',
  'count.action.many': '{count} AI actions',
  'count.member.one': '{count} household member',
  'count.member.many': '{count} household members',
  'count.seat.one': '{count} seat',
  'count.seat.many': '{count} seats',
  'plan.choose': 'Choose a plan',
  'plan.subtitle': 'AI actions include finding recipes. Pay with Telegram Stars.',
  'plan.billingCycle': 'Family renews every 30 days. Cancel anytime.',
  'plan.unlimitedManaged': 'The bot team manages your Unlimited plan. You have nothing to buy here.',
  'plan.current': 'Current plan',
  'plan.included': 'Included',
  'plan.manage': 'Manage plan',
  'plan.upgrade': 'Get Family plan',
  'plan.freePrice': '0 Stars',
  'plan.familyPrice': '{stars} Stars / 30 days',
  'plan.stars': '{count} Stars',
  'plan.needMore': 'Buy extra uses',
  'plan.topupReceipts': '+{count} receipts',
  'plan.topupActions': '+{count} AI actions',
  'plan.paymentsUnavailable': 'You can’t make a purchase right now.',
  'account.title': 'Account',
  'account.subtitle': 'These settings also apply in the chat.',
  'account.owner': 'Household owner',
  'account.member': 'Household member',
  'account.household': 'Household',
  'account.householdName': 'Household name',
  'account.seatsUsed': '{used} of {limit} member spots filled',
  'account.dailyDigest': 'Daily reminder',
  'account.deliveryTime': 'Reminder time',
  'account.timeZone': 'Time zone',
  'account.preferences': 'Preferences',
  'account.language': 'Language',
  'account.provider': 'AI service',
  'account.save': 'Save changes',
  'account.openChat': 'Open chat',
  'account.subscription': 'Subscription',
  'account.saving': 'Saving…',
  'account.saved': 'Changes saved',
  'manage.title': 'Manage Family plan',
  'manage.activeUntil': 'Active until {date}',
  'manage.renews': 'Telegram will renew this plan automatically.',
  'manage.cancelled': 'This plan won’t renew.',
  'manage.keep': 'Keep plan',
  'manage.cancel': 'Cancel renewal',
} as const

export type MessageKey = keyof typeof english

export const messages: Record<Locale, Record<MessageKey, string>> = {
  en: english,
  zh: {
    'brand.name': 'Pantry Manager',
    'nav.primary': '主导航',
    'nav.home': '首页',
    'nav.plans': '套餐',
    'nav.account': '账户',
    'error.openInTelegram.title': '请在 Telegram 中打开 Pantry Manager',
    'error.loadAccount': '账户没打开，请再试一次。',
    'error.tryAgain': '重试',
    'error.botUnavailable': '聊天链接暂时打不开，请稍后再试。',
    'error.checkout': '付款页面没打开，请再试一次。',
    'error.cancel': '暂时无法取消续订，请重试。',
    'error.save': '没能保存，请再试一次。',
    'loading.preparing': '正在打开账户…',
    'common.close': '关闭',
    'home.greeting.morning': '早上好，{name}',
    'home.greeting.afternoon': '下午好，{name}',
    'home.greeting.evening': '晚上好，{name}',
    'home.running': '您的家庭运转顺利。',
    'plan.free': '免费版',
    'plan.family': '家庭版',
    'plan.freePlan': '免费套餐',
    'plan.familyPlan': '家庭套餐',
    'plan.unlimitedPlan': '无限套餐',
    'home.viewPlans': '查看套餐',
    'usage.receipts': '收据',
    'usage.actions': 'AI 操作',
    'usage.usedOf': '已使用 {used}/{limit}',
    'usage.ariaUsedOf': '{label}：已使用 {used}/{limit}',
    'usage.unlimited': '无限',
    'usage.ariaUnlimited': '{label}：已使用 {used}，无限额度',
    'usage.resets': '{date} 恢复额度',
    'home.myHousehold': '我的家庭',
    'home.manage': '查看成员',
    'home.quickAccess': '快捷入口',
    'shortcut.pantry': '食材',
    'shortcut.cook': '找食谱',
    'shortcut.plan': '吃饭计划',
    'shortcut.shopping': '购物清单',
    'shortcut.favorites': '收藏食谱',
    'shortcut.preferences': '饮食喜好',
    'shortcut.stats': '食材统计',
    'count.receipt.one': '{count} 张收据',
    'count.receipt.many': '{count} 张收据',
    'count.action.one': '{count} 次 AI 操作',
    'count.action.many': '{count} 次 AI 操作',
    'count.member.one': '{count} 位家庭成员',
    'count.member.many': '{count} 位家庭成员',
    'count.seat.one': '{count} 个席位',
    'count.seat.many': '{count} 个席位',
    'plan.choose': '选一个套餐',
    'plan.subtitle': '找食谱会用到 AI 次数。用 Telegram Stars 付款。',
    'plan.billingCycle': '家庭套餐每 30 天续费，可随时取消。',
    'plan.unlimitedManaged': '机器人管理员负责你的不限量套餐。你不用在这里买东西。',
    'plan.current': '当前套餐',
    'plan.included': '已包含',
    'plan.manage': '管理套餐',
    'plan.upgrade': '购买家庭套餐',
    'plan.freePrice': '0 Stars',
    'plan.familyPrice': '{stars} Stars / 30 天',
    'plan.stars': '{count} Stars',
    'plan.needMore': '购买额外次数',
    'plan.topupReceipts': '+{count} 张收据',
    'plan.topupActions': '+{count} 次 AI 操作',
    'plan.paymentsUnavailable': '现在还不能购买。',
    'account.title': '账户',
    'account.subtitle': '这些设置在聊天里也会生效。',
    'account.owner': '家庭所有者',
    'account.member': '家庭成员',
    'account.household': '家庭',
    'account.householdName': '家庭名称',
    'account.seatsUsed': '已有 {used} 位成员，最多 {limit} 位',
    'account.dailyDigest': '每日提醒',
    'account.deliveryTime': '几点提醒',
    'account.timeZone': '时区',
    'account.preferences': '偏好设置',
    'account.language': '语言',
    'account.provider': 'AI 服务',
    'account.save': '保存更改',
    'account.openChat': '去聊天',
    'account.subscription': '订阅',
    'account.saving': '正在保存…',
    'account.saved': '更改已保存',
    'manage.title': '管理家庭套餐',
    'manage.activeUntil': '可以用到 {date}',
    'manage.renews': 'Telegram 会为这个套餐自动续费。',
    'manage.cancelled': '这个套餐到期后不会续费。',
    'manage.keep': '保留套餐',
    'manage.cancel': '取消续订',
  },
  fr: {
    'brand.name': 'Pantry Manager',
    'nav.primary': 'Navigation principale',
    'nav.home': 'Accueil',
    'nav.plans': 'Forfaits',
    'nav.account': 'Compte',
    'error.openInTelegram.title': 'Ouvrez Pantry Manager dans Telegram',
    'error.loadAccount': 'Votre compte ne s’est pas chargé. Réessayez.',
    'error.tryAgain': 'Réessayer',
    'error.botUnavailable': 'Le lien vers le bot est indisponible. Réessayez plus tard.',
    'error.checkout': 'La fenêtre de paiement ne s’est pas ouverte. Réessayez.',
    'error.cancel': 'Impossible d’annuler le renouvellement. Réessayez.',
    'error.save': 'Impossible d’enregistrer. Réessayez.',
    'loading.preparing': 'Ouverture de votre compte…',
    'common.close': 'Fermer',
    'home.greeting.morning': 'Bonjour, {name}',
    'home.greeting.afternoon': 'Bon après-midi, {name}',
    'home.greeting.evening': 'Bonsoir, {name}',
    'home.running': 'Tout roule pour votre foyer.',
    'plan.free': 'Gratuit',
    'plan.family': 'Famille',
    'plan.freePlan': 'Forfait gratuit',
    'plan.familyPlan': 'Forfait Famille',
    'plan.unlimitedPlan': 'Forfait illimité',
    'home.viewPlans': 'Voir les forfaits',
    'usage.receipts': 'Tickets',
    'usage.actions': 'Actions IA',
    'usage.usedOf': '{used} sur {limit} utilisés',
    'usage.ariaUsedOf': '{label} : {used} sur {limit} utilisés',
    'usage.unlimited': 'illimité',
    'usage.ariaUnlimited': '{label} : {used} utilisés, illimité',
    'usage.resets': 'Les compteurs repartent à zéro le {date}',
    'home.myHousehold': 'Mon foyer',
    'home.manage': 'Voir les membres',
    'home.quickAccess': 'Accès rapide',
    'shortcut.pantry': 'Garde-manger',
    'shortcut.cook': 'Trouver des recettes',
    'shortcut.plan': 'Plan de repas',
    'shortcut.shopping': 'Liste de courses',
    'shortcut.favorites': 'Recettes favorites',
    'shortcut.preferences': 'Préférences alimentaires',
    'shortcut.stats': 'Statistiques du stock',
    'count.receipt.one': '{count} ticket',
    'count.receipt.many': '{count} tickets',
    'count.action.one': '{count} action IA',
    'count.action.many': '{count} actions IA',
    'count.member.one': '{count} membre du foyer',
    'count.member.many': '{count} membres du foyer',
    'count.seat.one': '{count} place',
    'count.seat.many': '{count} places',
    'plan.choose': 'Choisir un forfait',
    'plan.subtitle': 'Chercher une recette compte parmi les actions IA. Payez avec les Telegram Stars.',
    'plan.billingCycle': 'Le forfait Famille se renouvelle tous les 30 jours. Annulez à tout moment.',
    'plan.unlimitedManaged': 'L’équipe du bot gère votre forfait illimité. Vous n’avez rien à acheter ici.',
    'plan.current': 'Forfait actuel',
    'plan.included': 'Inclus',
    'plan.manage': 'Gérer le forfait',
    'plan.upgrade': 'Choisir Famille',
    'plan.freePrice': '0 Stars',
    'plan.familyPrice': '{stars} Stars / 30 jours',
    'plan.stars': '{count} Stars',
    'plan.needMore': 'Acheter un supplément',
    'plan.topupReceipts': '+{count} tickets',
    'plan.topupActions': '+{count} actions IA',
    'plan.paymentsUnavailable': 'Vous ne pouvez pas faire d’achat pour le moment.',
    'account.title': 'Compte',
    'account.subtitle': 'Ces réglages s’appliquent aussi dans le chat.',
    'account.owner': 'Propriétaire du foyer',
    'account.member': 'Membre du foyer',
    'account.household': 'Foyer',
    'account.householdName': 'Nom du foyer',
    'account.seatsUsed': '{used} places prises sur {limit}',
    'account.dailyDigest': 'Rappel quotidien',
    'account.deliveryTime': 'Heure du rappel',
    'account.timeZone': 'Fuseau horaire',
    'account.preferences': 'Préférences',
    'account.language': 'Langue',
    'account.provider': 'Service IA',
    'account.save': 'Enregistrer les modifications',
    'account.openChat': 'Ouvrir le chat',
    'account.subscription': 'Abonnement',
    'account.saving': 'Enregistrement…',
    'account.saved': 'Modifications enregistrées',
    'manage.title': 'Gérer le forfait Famille',
    'manage.activeUntil': 'Actif jusqu’au {date}',
    'manage.renews': 'Telegram renouvellera ce forfait automatiquement.',
    'manage.cancelled': 'Ce forfait ne se renouvellera pas.',
    'manage.keep': 'Conserver le forfait',
    'manage.cancel': 'Annuler le renouvellement',
  },
  es: {
    'brand.name': 'Pantry Manager',
    'nav.primary': 'Navegación principal',
    'nav.home': 'Inicio',
    'nav.plans': 'Planes',
    'nav.account': 'Cuenta',
    'error.openInTelegram.title': 'Abre Pantry Manager en Telegram',
    'error.loadAccount': 'Tu cuenta no se cargó. Inténtalo de nuevo.',
    'error.tryAgain': 'Intentar de nuevo',
    'error.botUnavailable': 'El enlace al chat no está disponible. Inténtalo más tarde.',
    'error.checkout': 'No se abrió la ventana de pago. Inténtalo de nuevo.',
    'error.cancel': 'No se pudo cancelar la renovación. Inténtalo de nuevo.',
    'error.save': 'No se pudo guardar. Inténtalo de nuevo.',
    'loading.preparing': 'Abriendo tu cuenta…',
    'common.close': 'Cerrar',
    'home.greeting.morning': 'Buenos días, {name}',
    'home.greeting.afternoon': 'Buenas tardes, {name}',
    'home.greeting.evening': 'Buenas noches, {name}',
    'home.running': 'Todo va bien en tu hogar.',
    'plan.free': 'Gratis',
    'plan.family': 'Familiar',
    'plan.freePlan': 'Plan gratuito',
    'plan.familyPlan': 'Plan Familiar',
    'plan.unlimitedPlan': 'Plan ilimitado',
    'home.viewPlans': 'Ver planes',
    'usage.receipts': 'Recibos',
    'usage.actions': 'Acciones de IA',
    'usage.usedOf': '{used} de {limit} usados',
    'usage.ariaUsedOf': '{label}: {used} de {limit} usados',
    'usage.unlimited': 'ilimitado',
    'usage.ariaUnlimited': '{label}: {used} usados, ilimitado',
    'usage.resets': 'Los límites se restablecen el {date}',
    'home.myHousehold': 'Mi hogar',
    'home.manage': 'Ver miembros',
    'home.quickAccess': 'Acceso rápido',
    'shortcut.pantry': 'Despensa',
    'shortcut.cook': 'Buscar recetas',
    'shortcut.plan': 'Plan de comidas',
    'shortcut.shopping': 'Lista de compras',
    'shortcut.favorites': 'Recetas guardadas',
    'shortcut.preferences': 'Preferencias alimentarias',
    'shortcut.stats': 'Estadísticas',
    'count.receipt.one': '{count} recibo',
    'count.receipt.many': '{count} recibos',
    'count.action.one': '{count} acción de IA',
    'count.action.many': '{count} acciones de IA',
    'count.member.one': '{count} miembro del hogar',
    'count.member.many': '{count} miembros del hogar',
    'count.seat.one': '{count} plaza',
    'count.seat.many': '{count} plazas',
    'plan.choose': 'Elige un plan',
    'plan.subtitle': 'Buscar recetas cuenta como acción de IA. Paga con Telegram Stars.',
    'plan.billingCycle': 'El plan Familiar se renueva cada 30 días. Puedes cancelarlo cuando quieras.',
    'plan.unlimitedManaged': 'El equipo del bot administra tu plan ilimitado. No tienes que comprar nada aquí.',
    'plan.current': 'Plan actual',
    'plan.included': 'Incluido',
    'plan.manage': 'Administrar plan',
    'plan.upgrade': 'Elegir plan Familiar',
    'plan.freePrice': '0 Stars',
    'plan.familyPrice': '{stars} Stars / 30 días',
    'plan.stars': '{count} Stars',
    'plan.needMore': 'Comprar usos extra',
    'plan.topupReceipts': '+{count} recibos',
    'plan.topupActions': '+{count} acciones de IA',
    'plan.paymentsUnavailable': 'Ahora no puedes hacer compras.',
    'account.title': 'Cuenta',
    'account.subtitle': 'Estos ajustes también se usan en el chat.',
    'account.owner': 'Propietario del hogar',
    'account.member': 'Miembro del hogar',
    'account.household': 'Hogar',
    'account.householdName': 'Nombre del hogar',
    'account.seatsUsed': '{used} de {limit} plazas ocupadas',
    'account.dailyDigest': 'Avis diario',
    'account.deliveryTime': 'Hora del aviso',
    'account.timeZone': 'Zona horaria',
    'account.preferences': 'Preferencias',
    'account.language': 'Idioma',
    'account.provider': 'Servicio de IA',
    'account.save': 'Guardar cambios',
    'account.openChat': 'Abrir el chat',
    'account.subscription': 'Suscripción',
    'account.saving': 'Guardando…',
    'account.saved': 'Cambios guardados',
    'manage.title': 'Administrar plan Familiar',
    'manage.activeUntil': 'Activo hasta el {date}',
    'manage.renews': 'Telegram renovará este plan automáticamente.',
    'manage.cancelled': 'Este plan no se renovará.',
    'manage.keep': 'Mantener plan',
    'manage.cancel': 'Cancelar renovación',
  },
}

export function resolveLocale(value: string | undefined): Locale {
  const language = value?.toLowerCase().split(/[-_]/)[0]
  return supportedLocales.includes(language as Locale) ? (language as Locale) : 'en'
}

export function detectLocale(): Locale {
  return resolveLocale(
    window.Telegram?.WebApp.initDataUnsafe?.user?.language_code ?? navigator.language,
  )
}

export function t(
  locale: Locale,
  key: MessageKey,
  values: TranslationValues = {},
): string {
  return messages[locale][key].replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = values[name]
    return value === undefined ? match : String(value)
  })
}

export function formatNumber(locale: Locale, value: number): string {
  return new Intl.NumberFormat(localeTags[locale]).format(value)
}

export function formatShortDate(
  locale: Locale,
  value: Date,
  timeZone?: string,
): string {
  const options: Intl.DateTimeFormatOptions = {
    month: 'short',
    day: 'numeric',
  }
  try {
    return new Intl.DateTimeFormat(localeTags[locale], {
      ...options,
      ...(timeZone ? { timeZone } : {}),
    }).format(value)
  } catch {
    return new Intl.DateTimeFormat(localeTags[locale], options).format(value)
  }
}

export function formatDigestHour(locale: Locale, hour: number): string {
  return new Intl.DateTimeFormat(localeTags[locale], {
    hour: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(2026, 0, 1, hour)))
}

export function hourInTimeZone(timeZone: string): number {
  try {
    const hour = new Intl.DateTimeFormat('en-US', {
      hour: 'numeric',
      hourCycle: 'h23',
      timeZone,
    })
      .formatToParts(new Date())
      .find(part => part.type === 'hour')?.value
    return hour ? Number(hour) : new Date().getHours()
  } catch {
    return new Date().getHours()
  }
}

export function greetingKey(hour: number): MessageKey {
  if (hour >= 17) return 'home.greeting.evening'
  if (hour >= 12) return 'home.greeting.afternoon'
  return 'home.greeting.morning'
}

export function countLabel(
  locale: Locale,
  count: number,
  singular: MessageKey,
  plural: MessageKey,
): string {
  return t(locale, count === 1 ? singular : plural, {
    count: formatNumber(locale, count),
  })
}

export function planTitle(
  locale: Locale,
  code: string,
  fallback: string,
): string {
  if (code === 'free') return t(locale, 'plan.free')
  if (code === 'family_monthly') return t(locale, 'plan.family')
  if (code === 'topup_receipts_50') {
    return t(locale, 'plan.topupReceipts', {
      count: formatNumber(locale, 50),
    })
  }
  if (code === 'topup_actions_150') {
    return t(locale, 'plan.topupActions', {
      count: formatNumber(locale, 150),
    })
  }
  return fallback
}
