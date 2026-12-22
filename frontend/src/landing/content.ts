/**
 * Text of the public landing page. English is the source; a language without its own copy
 * reads the English one (see `landingFor`).
 */

export interface LandingContent {
  nav: { features: string; how: string; pricing: string; faq: string; guide: string; signIn: string; start: string; dashboard: string }
  hero: { eyebrow: string; title: string; titleAccent: string; body: string; primary: string; secondary: string; note: string }
  preview: { gross: string; net: string; mrr: string; ads: string; chart: string; sources: string; demo: string }
  sourcesTitle: string
  features: { title: string; desc: string; items: { title: string; body: string }[] }
  how: { title: string; desc: string; steps: { title: string; body: string }[] }
  trust: { title: string; body: string; points: string[] }
  pricing: {
    title: string
    desc: string
    free: { name: string; tagline: string; items: string[]; cta: string }
    pro: { name: string; tagline: string; items: string[]; cta: string; badge: string }
    selfHost: string
  }
  faq: { title: string; items: { q: string; a: string }[] }
  final: { title: string; body: string; cta: string }
  footer: { tagline: string; language: string }
}

const en: LandingContent = {
  nav: { features: 'Features', how: 'How it works', pricing: 'Pricing', faq: 'FAQ', guide: 'For developers', signIn: 'Sign in', start: 'Get started', dashboard: 'Open dashboard' },
  hero: {
    eyebrow: 'For indie developers and small studios',
    title: 'All your app revenue,',
    titleAccent: 'one dashboard.',
    body: 'DevPulse brings App Store, Google Play, AdMob, RevenueCat and Stripe together with your own users, crashes and feedback. See what you earn, what changed and why, without opening five consoles every morning.',
    primary: 'Start free',
    secondary: 'Sign in',
    note: 'Starts with demo data, so you can explore before connecting anything.',
  },
  preview: { gross: 'Gross revenue', net: 'Net revenue', mrr: 'MRR', ads: 'Ad earnings', chart: 'Revenue, last 30 days', sources: 'By source', demo: 'Demo data' },
  sourcesTitle: 'Reads from the platforms you already use',
  features: {
    title: 'Everything an app business needs to watch',
    desc: 'Money from the stores, plus what the stores never tell you about your users.',
    items: [
      { title: 'Revenue, net of everything', body: 'Gross, refunds, store commissions and net, by app, store and day. Each transaction counted once, even when two providers report it.' },
      { title: 'Subscriptions', body: 'MRR, ARR, active, new and cancelled subscriptions, 30-day churn and ARPU across iOS, Android and the web.' },
      { title: 'Advertising', body: 'AdMob earnings, impressions, CTR and eCPM next to your store revenue, so you see the whole picture.' },
      { title: 'Insights in plain language', body: '“Cancellations rose 18%”, “Vyntro’s eCPM is falling”. DevPulse compares every period with the one before and tells you what matters.' },
      { title: 'Your users, not just your sales', body: 'A small SDK shows who uses your apps, where they came from, who pays and who is on a trial.' },
      { title: 'Crashes, logs, feedback, push', body: 'Grouped crashes, searchable logs, in-app feedback and push notifications to any segment, in the same place.' },
    ],
  },
  how: {
    title: 'Up and running in minutes',
    desc: 'No code needed for revenue. The SDK is optional.',
    steps: [
      { title: 'Create an account', body: 'Your workspace opens with demo data for four sample apps, so every page already has something to show.' },
      { title: 'Connect read-only keys', body: 'Paste App Store Connect, Google Play, AdMob, RevenueCat or Stripe keys. The first sync loads the last 90 days.' },
      { title: 'Add the SDK when you want more', body: 'Copy one file or call a plain HTTPS endpoint to unlock users, sources, crashes, logs and feedback.' },
    ],
  },
  trust: {
    title: 'Your keys and data stay yours',
    body: 'DevPulse runs on your own server or a single Docker container. Nothing is sent to us.',
    points: [
      'Read-only keys are enough; full Stripe secret keys are refused on purpose.',
      'Keys are verified, encrypted at rest and never sent back to the browser.',
      'Self-host on any Docker host, Coolify or Dokploy; SQLite or PostgreSQL.',
      'Delete a user’s personal data with one call; logs and events expire automatically.',
    ],
  },
  pricing: {
    title: 'Simple plans',
    desc: 'Start free with one app. Pro opens your whole store.',
    free: {
      name: 'Free',
      tagline: 'A first look, with one app',
      items: ['Dashboard of one app', 'All five integrations', 'SDK data is collected from day one'],
      cta: 'Start free',
    },
    pro: {
      name: 'Pro',
      tagline: 'Money plus the people behind it',
      items: ['Everything in Free, for all your apps', 'Revenue, Subscriptions, Advertising', 'Insights, e-mail alerts and weekly digest', 'Users, Premium users, Sources', 'Crashes, Logs, Feedback', 'Push notifications', 'SDK data is collected on every plan'],
      cta: 'Try it with demo data',
      badge: 'Most popular',
    },
    selfHost: 'Self-hosting for yourself? Set DEFAULT_PLAN=pro and every module is unlocked.',
  },
  faq: {
    title: 'Questions',
    items: [
      { q: 'Do I need to write code?', a: 'Not for revenue, subscriptions and ads: those come from read-only keys. Only the user, crash, log and feedback pages need the SDK in your app.' },
      { q: 'Which platforms are supported?', a: 'App Store Connect (iOS, macOS), Google Play Console, AdMob, RevenueCat and Stripe. The SDK works from JavaScript, React Native, Kotlin, Swift, Flutter, Unity or any backend.' },
      { q: 'Is my data safe?', a: 'DevPulse runs on your server. Keys are encrypted, read-only access is enough, and nothing is shared with third parties.' },
      { q: 'Can I try it without connecting anything?', a: 'Yes. Every new workspace starts with clearly labelled demo data, and a guided tour shows where everything is.' },
    ],
  },
  final: { title: 'Stop opening five consoles every morning.', body: 'Create a workspace and explore with demo data in under a minute.', cta: 'Create your workspace' },
  footer: { tagline: 'Revenue & analytics for indie developers', language: 'Language' },
}

const az: LandingContent = {
  nav: { features: 'İmkanlar', how: 'Necə işləyir', pricing: 'Qiymətlər', faq: 'Suallar', guide: 'Developerlər üçün', signIn: 'Daxil ol', start: 'Başla', dashboard: 'Panelə keç' },
  hero: {
    eyebrow: 'Müstəqil tərtibatçılar və kiçik studiyalar üçün',
    title: 'Tətbiqlərinin bütün gəliri',
    titleAccent: 'bir paneldə.',
    body: 'DevPulse App Store, Google Play, AdMob, RevenueCat və Stripe məlumatlarını öz istifadəçilərin, çökmələr və rəylərlə bir yerə toplayır. Hər səhər beş konsol açmadan nə qazandığını, nəyin dəyişdiyini və niyə dəyişdiyini gör.',
    primary: 'Pulsuz başla',
    secondary: 'Daxil ol',
    note: 'Demo məlumatlarla açılır: heç nə qoşmadan əvvəl hər şeyə baxa bilərsən.',
  },
  preview: { gross: 'Ümumi gəlir', net: 'Xalis gəlir', mrr: 'MRR', ads: 'Reklam gəliri', chart: 'Gəlir, son 30 gün', sources: 'Mənbəyə görə', demo: 'Demo məlumatlar' },
  sourcesTitle: 'Artıq istifadə etdiyin platformalardan oxuyur',
  features: {
    title: 'Tətbiq biznesinə lazım olan hər şey',
    desc: 'Mağazalardan gələn pul və mağazaların istifadəçilər haqqında heç vaxt demədikləri.',
    items: [
      { title: 'Gəlir, hər şey çıxıldıqdan sonra', body: 'Ümumi gəlir, geri qaytarmalar, mağaza komissiyaları və xalis gəlir: tətbiqə, mağazaya və günə görə. İki provayder eyni əməliyyatı göndərsə belə, o bir dəfə sayılır.' },
      { title: 'Abunələr', body: 'iOS, Android və veb üzrə MRR, ARR, aktiv, yeni və ləğv olunmuş abunələr, 30 günlük churn və ARPU.' },
      { title: 'Reklam', body: 'AdMob qazancı, göstərişlər, CTR və eCPM mağaza gəlirinin yanında: tam mənzərəni görürsən.' },
      { title: 'Sadə dildə təhlillər', body: '"Ləğvetmələr 18% artıb", "Vyntro-nun eCPM-i düşür". DevPulse hər dövrü əvvəlki ilə müqayisə edir və vacib olanı deyir.' },
      { title: 'Təkcə satışlar yox, istifadəçilər də', body: 'Kiçik SDK tətbiqindən kimin istifadə etdiyini, haradan gəldiyini, kimin ödədiyini və kimin sınaq müddətində olduğunu göstərir.' },
      { title: 'Çökmələr, loqlar, rəylər, push', body: 'Qruplaşdırılmış çökmələr, axtarışlı loqlar, tətbiqdaxili rəylər və istənilən seqmentə push bildirişləri. Hamısı bir yerdə.' },
    ],
  },
  how: {
    title: 'Bir neçə dəqiqəyə hazır',
    desc: 'Gəlir üçün kod lazım deyil. SDK isə istəyə görədir.',
    steps: [
      { title: 'Hesab yarat', body: 'İş sahən dörd nümunə tətbiqin demo məlumatları ilə açılır: hər səhifədə artıq baxmalı nəsə olur.' },
      { title: 'Yalnız oxuma açarlarını qoş', body: 'App Store Connect, Google Play, AdMob, RevenueCat və ya Stripe açarlarını yapışdır. İlk sinxronizasiya son 90 günü yükləyir.' },
      { title: 'Daha çoxu lazım olanda SDK əlavə et', body: 'Bir faylı kopyala və ya adi HTTPS endpoint-ə müraciət et: istifadəçilər, mənbələr, çökmələr, loqlar və rəylər açılır.' },
    ],
  },
  trust: {
    title: 'Açarların və məlumatların sənin olaraq qalır',
    body: 'DevPulse öz serverində və ya tək Docker konteynerində işləyir. Bizə heç nə göndərilmir.',
    points: [
      'Yalnız oxuma açarları kifayətdir. Tam Stripe secret key-i qəsdən qəbul olunmur.',
      'Açarlar yoxlanılır, şifrələnmiş saxlanılır və heç vaxt brauzerə qaytarılmır.',
      'İstənilən Docker hostunda, Coolify və ya Dokploy-da işləyir. SQLite və ya PostgreSQL.',
      'İstifadəçinin şəxsi məlumatları bir çağırışla silinir. Loqlar və hadisələr avtomatik silinir.',
    ],
  },
  pricing: {
    title: 'Sadə planlar',
    desc: 'Bir tətbiqlə pulsuz başla. Pro bütün mağazanı açır.',
    free: {
      name: 'Pulsuz',
      tagline: 'Bir tətbiqlə ilk tanışlıq',
      items: ['Bir tətbiqin idarə paneli', 'Beş inteqrasiyanın hamısı', 'SDK məlumatları ilk gündən toplanır'],
      cta: 'Pulsuz başla',
    },
    pro: {
      name: 'Pro',
      tagline: 'Pul və onun arxasındakı insanlar',
      items: ['Pulsuz plandakı hər şey, bütün tətbiqlər üçün', 'Gəlir, Abunələr, Reklam', 'Təhlillər, e-poçt xəbərdarlıqları və həftəlik xülasə', 'İstifadəçilər, Premium istifadəçilər, Mənbələr', 'Çökmələr, Loqlar, Rəylər', 'Push bildirişləri', 'SDK məlumatları bütün planlarda toplanır'],
      cta: 'Demo məlumatlarla sına',
      badge: 'Ən populyar',
    },
    selfHost: 'Özün üçün host edirsən? DEFAULT_PLAN=pro təyin et, bütün modullar açılacaq.',
  },
  faq: {
    title: 'Suallar',
    items: [
      { q: 'Kod yazmalıyam?', a: 'Gəlir, abunə və reklam üçün yox: onlar yalnız oxuma açarlarından gəlir. Yalnız istifadəçi, çökmə, log və rəy səhifələri üçün tətbiqində SDK lazımdır.' },
      { q: 'Hansı platformalar dəstəklənir?', a: 'App Store Connect (iOS, macOS), Google Play Console, AdMob, RevenueCat və Stripe. SDK JavaScript, React Native, Kotlin, Swift, Flutter, Unity və istənilən backend-dən işləyir.' },
      { q: 'Məlumatlarım təhlükəsizdirmi?', a: 'DevPulse sənin serverində işləyir. Açarlar şifrələnir, yalnız oxuma icazəsi kifayətdir və heç nə üçüncü tərəflə paylaşılmır.' },
      { q: 'Heç nə qoşmadan yoxlaya bilərəm?', a: 'Bəli. Hər yeni iş sahəsi aydın işarələnmiş demo məlumatlarla açılır, bələdçi tur isə hər şeyin harada olduğunu göstərir.' },
    ],
  },
  final: { title: 'Hər səhər beş konsol açmağa son.', body: 'İş sahəsi yarat və bir dəqiqədən az müddətdə demo məlumatlarla hər şeyə bax.', cta: 'İş sahəni yarat' },
  footer: { tagline: 'Müstəqil tərtibatçılar üçün gəlir və analitika', language: 'Dil' },
}

const BY_LANG: Record<string, LandingContent> = { en, az }

export function landingFor(code: string): LandingContent {
  return BY_LANG[code] ?? en
}
