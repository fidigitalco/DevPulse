import ru from './ru'
import tr from './tr'

/**
 * Text of the public landing page. English is the source; a language without its own copy
 * reads the English one (see `landingFor`).
 */

export interface LandingContent {
  nav: { features: string; how: string; pricing: string; faq: string; guide: string; signIn: string; start: string; dashboard: string }
  hero: { eyebrow: string; title: string; titleAccent: string; body: string; primary: string; secondary: string; note: string; plan: string }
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
    body: 'Your stores, subscriptions, ad revenue and ad spend in one place. See what you earned, what the ads cost and what is left, without opening ten consoles every morning.',
    primary: 'Start free',
    secondary: 'Sign in',
    note: 'Starts with demo data, so you can explore before connecting anything.',
    plan: 'Free: 2 apps and the last 30 days. Pro: every app, the full history and live notifications.',
  },
  preview: { gross: 'Gross revenue', net: 'Net revenue', mrr: 'MRR', ads: 'Ad earnings', chart: 'Revenue, last 30 days', sources: 'By source', demo: 'Demo data' },
  sourcesTitle: 'Reads from the platforms you already use',
  features: {
    title: 'Everything an app business needs to watch',
    desc: 'Money from the stores, plus what the stores never tell you about your users.',
    items: [
      { title: 'Revenue, net of everything', body: 'Gross, refunds, store commissions and net, by app, store and day. Each transaction counted once, even when two providers report it.' },
      { title: 'Subscriptions', body: 'MRR, ARR, active, new and cancelled subscriptions, 30-day churn and ARPU across iOS, Android and the web.' },
      { title: 'What is left after ads', body: 'Apple Ads, Google Ads and Meta Ads spend next to real store income: ROAS, cost per install and what remains, for every app and campaign.' },
      { title: 'Ad revenue', body: 'AdMob, AppLovin MAX and Unity LevelPlay earnings, impressions and eCPM, with money that two of them report counted once.' },
      { title: 'Store reviews', body: 'App Store and Google Play reviews in one list. Filter by rating, find the unanswered ones and reply from DevPulse.' },
      { title: 'A report in Telegram, Slack or Discord', body: 'Yesterday in one message every morning, and an alert when revenue changes sharply or a sync fails.' },
      { title: 'Insights in plain language', body: 'DevPulse tells you what changed: “Cancellations rose 18%”, “Ad earnings per 1,000 impressions are falling”. Every period is compared with the one before.' },
      { title: 'Your users, not just your sales', body: 'A small SDK shows who uses your apps, where they came from, who pays and who is on a trial.' },
      { title: 'Crashes, logs, feedback, push', body: 'Grouped crashes, searchable logs, in-app feedback and push notifications to any segment, in the same place.' },
    ],
  },
  how: {
    title: 'Up and running in minutes',
    desc: 'No code needed for revenue. The SDK is optional.',
    steps: [
      { title: 'Create an account', body: 'Your workspace opens with demo data for four sample apps, so every page already has something to show.' },
      { title: 'Connect read-only keys', body: 'Paste the keys of your stores, payment and ad accounts; every step is explained. The first sync loads the last 90 days.' },
      { title: 'Add the SDK when you want more', body: 'Copy one file or call a plain HTTPS endpoint to unlock users, sources, crashes, logs and feedback.' },
    ],
  },
  trust: {
    title: 'Your keys and data stay yours',
    body: 'Use DevPulse here, or run it on your own server as a single Docker container.',
    points: [
      'Read-only keys are enough; full Stripe secret keys are refused on purpose.',
      'Keys are verified, encrypted at rest and never sent back to the browser.',
      'Self-host on any Docker host, Coolify or Dokploy; SQLite or PostgreSQL.',
      'Delete your account and all of its data yourself, at any time.',
    ],
  },
  pricing: {
    title: 'Simple plans',
    desc: 'Start free with two apps. Pro opens everything, for as many apps as you have.',
    free: {
      name: 'Free',
      tagline: 'For your first apps',
      items: ['Dashboard of 2 apps', 'The last 30 days', 'All 12 integrations', 'SDK data is collected from day one'],
      cta: 'Start free',
    },
    pro: {
      name: 'Pro',
      tagline: 'Money plus the people behind it',
      items: ['Unlimited apps and full history', 'Ad spend, ROAS and what is left after ads', 'Revenue, Subscriptions, Advertising', 'Store reviews with replies', 'Telegram, Slack and Discord reports', 'Insights, e-mail alerts and weekly digest', 'Users, Premium users, Sources', 'Crashes, Logs, Feedback', 'Push notifications', 'Live notifications with sound: new users, payments, deleted accounts'],
      cta: 'Try it with demo data',
      badge: 'Most popular',
    },
    selfHost: 'Self-hosting for yourself? Set DEFAULT_PLAN=pro and every module is unlocked.',
  },
  faq: {
    title: 'Questions',
    items: [
      { q: 'Do I need to write code?', a: 'Not for revenue, subscriptions and ads: those come from read-only keys. Only the user, crash, log and feedback pages need the SDK in your app.' },
      { q: 'Which platforms are supported?', a: 'App Store Connect, Google Play Console and RevenueCat; Stripe, Paddle and Lemon Squeezy; AdMob, AppLovin MAX and Unity LevelPlay; Apple Ads, Google Ads and Meta Ads. Any other ad channel can be added by hand or from a CSV file. The SDK works from JavaScript, React Native, Kotlin, Swift, Flutter, Unity or any backend.' },
      { q: 'Is “after ad spend” my profit?', a: 'No. It is net revenue minus what your ads cost. Taxes, salaries, servers and other costs are not in it, and DevPulse says so wherever the number appears.' },
      { q: 'Is my data safe?', a: 'Keys are encrypted and never sent back to the browser, and read-only access is enough. If you prefer, run DevPulse on your own server.' },
      { q: 'Can I try it without connecting anything?', a: 'Yes. Every new workspace starts with clearly labelled demo data, and a guided tour shows where everything is.' },
    ],
  },
  final: { title: 'Stop opening ten consoles every morning.', body: 'Create a workspace and explore with demo data in under a minute.', cta: 'Create your workspace' },
  footer: { tagline: 'Revenue & analytics for indie developers', language: 'Language' },
}

const az: LandingContent = {
  nav: { features: 'İmkanlar', how: 'Necə işləyir', pricing: 'Qiymətlər', faq: 'Suallar', guide: 'Developerlər üçün', signIn: 'Daxil ol', start: 'Başla', dashboard: 'Panelə keç' },
  hero: {
    eyebrow: 'Müstəqil tərtibatçılar və kiçik studiyalar üçün',
    title: 'Tətbiqlərinin bütün gəliri',
    titleAccent: 'bir paneldə.',
    body: 'Mağazalar, abunələr, reklam gəliri və reklam xərci bir yerdə. Hər səhər on konsol açmadan nə qazandığını, reklamın neçəyə başa gəldiyini və nə qaldığını gör.',
    primary: 'Pulsuz başla',
    secondary: 'Daxil ol',
    note: 'Demo məlumatlarla açılır: heç nə qoşmadan əvvəl hər şeyə baxa bilərsən.',
    plan: 'Pulsuz: 2 tətbiq və son 30 gün. Pro: bütün tətbiqlər, bütün tarixçə və canlı bildirişlər.',
  },
  preview: { gross: 'Ümumi gəlir', net: 'Xalis gəlir', mrr: 'MRR', ads: 'Reklam gəliri', chart: 'Gəlir, son 30 gün', sources: 'Mənbəyə görə', demo: 'Demo məlumatlar' },
  sourcesTitle: 'Artıq istifadə etdiyin platformalardan oxuyur',
  features: {
    title: 'Tətbiq biznesinə lazım olan hər şey',
    desc: 'Mağazalardan gələn pul və mağazaların istifadəçilər haqqında heç vaxt demədikləri.',
    items: [
      { title: 'Gəlir, hər şey çıxıldıqdan sonra', body: 'Ümumi gəlir, geri qaytarmalar, mağaza komissiyaları və xalis gəlir: tətbiqə, mağazaya və günə görə. İki provayder eyni əməliyyatı göndərsə belə, o bir dəfə sayılır.' },
      { title: 'Abunələr', body: 'iOS, Android və veb üzrə MRR, ARR, aktiv, yeni və ləğv olunmuş abunələr, 30 günlük churn və ARPU.' },
      { title: 'Reklamdan sonra nə qalır', body: 'Apple Ads, Google Ads və Meta Ads xərci real mağaza gəlirinin yanında: hər tətbiq və kampaniya üzrə ROAS, quraşdırma dəyəri və qalan məbləğ.' },
      { title: 'Reklam gəliri', body: 'AdMob, AppLovin MAX və Unity LevelPlay qazancı, göstərişlər və eCPM. İkisinin bildirdiyi eyni pul bir dəfə sayılır.' },
      { title: 'Mağaza rəyləri', body: 'App Store və Google Play rəyləri bir siyahıda. Reytinqə görə süz, cavabsızları tap və birbaşa DevPulse-dan cavab yaz.' },
      { title: 'Telegram, Slack və ya Discord-da hesabat', body: 'Hər səhər dünənin nəticəsi bir mesajda. Gəlir kəskin dəyişəndə və ya sinxronizasiya alınmayanda xəbərdarlıq.' },
      { title: 'Sadə dildə təhlillər', body: 'DevPulse nəyin dəyişdiyini sadə dillə deyir: «Ləğvetmələr 18% artıb», «Hər 1000 göstərişdən reklam gəliri azalır». Hər dövr əvvəlki ilə müqayisə olunur.' },
      { title: 'Təkcə satışlar yox, istifadəçilər də', body: 'Kiçik SDK tətbiqindən kimin istifadə etdiyini, haradan gəldiyini, kimin ödədiyini və kimin sınaq müddətində olduğunu göstərir.' },
      { title: 'Çökmələr, loqlar, rəylər, push', body: 'Qruplaşdırılmış çökmələr, axtarışlı loqlar, tətbiqdaxili rəylər və istənilən seqmentə push bildirişləri. Hamısı bir yerdə.' },
    ],
  },
  how: {
    title: 'Bir neçə dəqiqəyə hazır',
    desc: 'Gəlir üçün kod lazım deyil. SDK isə istəyə görədir.',
    steps: [
      { title: 'Hesab yarat', body: 'İş sahən dörd nümunə tətbiqin demo məlumatları ilə açılır: hər səhifədə artıq baxmalı nəsə olur.' },
      { title: 'Yalnız oxuma açarlarını qoş', body: 'Mağaza, ödəniş və reklam hesablarının açarlarını yapışdır, hər addım izah olunur. İlk sinxronizasiya son 90 günü yükləyir.' },
      { title: 'Daha çoxu lazım olanda SDK əlavə et', body: 'Bir faylı kopyala və ya adi HTTPS endpoint-ə müraciət et: istifadəçilər, mənbələr, çökmələr, loqlar və rəylər açılır.' },
    ],
  },
  trust: {
    title: 'Açarların və məlumatların sənin olaraq qalır',
    body: 'DevPulse-dan burada istifadə et və ya onu öz serverində tək Docker konteynerində işlət.',
    points: [
      'Yalnız oxuma açarları kifayətdir. Tam Stripe secret key-i qəsdən qəbul olunmur.',
      'Açarlar yoxlanılır, şifrələnmiş saxlanılır və heç vaxt brauzerə qaytarılmır.',
      'İstənilən Docker hostunda, Coolify və ya Dokploy-da işləyir. SQLite və ya PostgreSQL.',
      'Hesabını və onun bütün məlumatlarını istənilən vaxt özün silə bilərsən.',
    ],
  },
  pricing: {
    title: 'Sadə planlar',
    desc: 'İki tətbiqlə pulsuz başla. Pro hər şeyi açır, neçə tətbiqin olursa olsun.',
    free: {
      name: 'Pulsuz',
      tagline: 'İlk tətbiqlərin üçün',
      items: ['2 tətbiqin idarə paneli', 'Son 30 gün', '12 inteqrasiyanın hamısı', 'SDK məlumatları ilk gündən toplanır'],
      cta: 'Pulsuz başla',
    },
    pro: {
      name: 'Pro',
      tagline: 'Pul və onun arxasındakı insanlar',
      items: ['Limitsiz tətbiq və bütün tarixçə', 'Reklam xərci, ROAS və reklamdan sonra qalan məbləğ', 'Gəlir, Abunələr, Reklam', 'Mağaza rəyləri və onlara cavab', 'Telegram, Slack və Discord hesabatları', 'Təhlillər, e-poçt xəbərdarlıqları və həftəlik xülasə', 'İstifadəçilər, Premium istifadəçilər, Mənbələr', 'Çökmələr, Loqlar, Rəylər', 'Push bildirişləri', 'Səsli canlı bildirişlər: yeni istifadəçi, ödəniş, silinən hesab'],
      cta: 'Demo məlumatlarla sına',
      badge: 'Ən populyar',
    },
    selfHost: 'Özün üçün host edirsən? DEFAULT_PLAN=pro təyin et, bütün modullar açılacaq.',
  },
  faq: {
    title: 'Suallar',
    items: [
      { q: 'Kod yazmalıyam?', a: 'Gəlir, abunə və reklam üçün yox: onlar yalnız oxuma açarlarından gəlir. Yalnız istifadəçi, çökmə, log və rəy səhifələri üçün tətbiqində SDK lazımdır.' },
      { q: 'Hansı platformalar dəstəklənir?', a: 'App Store Connect, Google Play Console və RevenueCat; Stripe, Paddle və Lemon Squeezy; AdMob, AppLovin MAX və Unity LevelPlay; Apple Ads, Google Ads və Meta Ads. Qalan reklam kanallarını əl ilə və ya CSV faylı ilə əlavə etmək olur. SDK JavaScript, React Native, Kotlin, Swift, Flutter, Unity və istənilən backend-dən işləyir.' },
      { q: '“Reklam xərcindən sonra” mənim mənfəətimdir?', a: 'Xeyr. Bu, xalis gəlirdən reklam xərci çıxılmış məbləğdir. Vergilər, maaşlar, serverlər və digər xərclər daxil deyil. DevPulse bunu rəqəmin göründüyü hər yerdə yazır.' },
      { q: 'Məlumatlarım təhlükəsizdirmi?', a: 'Açarlar şifrələnir və heç vaxt brauzerə qaytarılmır, yalnız oxuma icazəsi kifayətdir. İstəsən, DevPulse-u öz serverində işlədə bilərsən.' },
      { q: 'Heç nə qoşmadan yoxlaya bilərəm?', a: 'Bəli. Hər yeni iş sahəsi aydın işarələnmiş demo məlumatlarla açılır, bələdçi tur isə hər şeyin harada olduğunu göstərir.' },
    ],
  },
  final: { title: 'Hər səhər on konsol açmağa son.', body: 'İş sahəsi yarat və bir dəqiqədən az müddətdə demo məlumatlarla hər şeyə bax.', cta: 'İş sahəni yarat' },
  footer: { tagline: 'Müstəqil tərtibatçılar üçün gəlir və analitika', language: 'Dil' },
}

const BY_LANG: Record<string, LandingContent> = { en, az, tr, ru }

export function landingFor(code: string): LandingContent {
  return BY_LANG[code] ?? en
}
