/**
 * Text of the public integration guide (/guide): what an app developer has to build into their
 * own app or server so that DevPulse can show their users, premium, sources, crashes and so on.
 *
 * English is the source; a language without its own copy reads the English one (see `guideFor`).
 * The code samples are the same in every language: `{endpoint}` is replaced with this server's
 * ingest address.
 */

export interface GuideRow {
  pages: string
  from: string
  you: string
  code: boolean
}

export interface GuideMoment {
  when: string
  call: string
  send: string
  fills: string
  where: 'server' | 'app' | 'both'
}

export interface GuideContent {
  nav: { back: string; signIn: string; start: string; dashboard: string; help: string }
  hero: { eyebrow: string; title: string; body: string }
  toc: { overview: string; key: string; where: string; moments: string; existing: string; code: string; rules: string; check: string; faq: string }
  overview: { title: string; desc: string; colPages: string; colFrom: string; colYou: string; noCode: string; code: string; rows: GuideRow[] }
  key: { title: string; steps: string[]; endpointLabel: string; keyLabel: string; keyNote: string }
  where: {
    title: string
    desc: string
    server: { title: string; when: string; pros: string[]; sends: string }
    app: { title: string; when: string; pros: string[]; sends: string }
    both: string
    recommended: string
  }
  moments: { title: string; desc: string; colWhen: string; colCall: string; colSend: string; colFills: string; server: string; app: string; both: string; rows: GuideMoment[] }
  existing: { title: string; body: string[] }
  code: { title: string; desc: string; copy: string; copied: string; more: string }
  rules: { title: string; items: { title: string; body: string }[] }
  check: { title: string; steps: string[] }
  faq: { title: string; items: { q: string; a: string }[] }
  final: { title: string; body: string; cta: string }
}

const en: GuideContent = {
  nav: { back: 'Home', signIn: 'Sign in', start: 'Get started', dashboard: 'Open dashboard', help: 'Help' },
  hero: {
    eyebrow: 'Integration guide for app developers',
    title: 'What to add to your app so DevPulse shows your users',
    body: 'Revenue and downloads come from the stores and need no code. Your users, who pays, where they came from, crashes and feedback live in your own app and server, so your app has to send them. This page shows what to send, from where, and when.',
  },
  toc: {
    overview: 'What fills which page',
    key: '1. Get your key',
    where: '2. Server or app',
    moments: '3. What to send and when',
    existing: '4. Users you already have',
    code: 'Code',
    rules: 'Rules',
    check: '5. Check it works',
    faq: 'Questions',
  },
  overview: {
    title: 'What fills which page',
    desc: 'Two kinds of data. The store and ad accounts only know money and downloads; they never see your accounts. Everything about your users has to come from you.',
    colPages: 'Pages',
    colFrom: 'Data comes from',
    colYou: 'What you do',
    noCode: 'No code',
    code: 'Code',
    rows: [
      { pages: 'Dashboard, Revenue, Subscriptions, Advertising, Ad spend, Store reviews', from: 'The 12 store, payment and ad integrations', you: 'Connect the accounts in Integrations. The Help page shows where to get each key.', code: false },
      { pages: 'Users, Premium users, Sources', from: 'Your server or your app', you: 'Send each user with identify: who they are, whether they pay, where they came from.', code: true },
      { pages: 'Crashes, Logs, Feedback', from: 'Your app', you: 'Send errors, log lines and the feedback form from the app.', code: true },
      { pages: 'Notifications', from: 'Your app and Firebase', you: 'Send each device’s push token and add your Firebase key to the app in DevPulse.', code: true },
    ],
  },
  key: {
    title: '1. Get your address and key',
    steps: [
      'Sign in to DevPulse and add your app under Applications.',
      'Open the app. In its SDK section, copy the ingest key; it starts with dpk_.',
      'Every request goes to the address below with the key in the X-DevPulse-Key header.',
    ],
    endpointLabel: 'Address',
    keyLabel: 'Header',
    keyNote: 'The key can only add data to its own app and cannot read anything, so it is safe inside the app. If it leaks, press New key: the old one stops working at once.',
  },
  where: {
    title: '2. Send from your server, your app, or both',
    desc: 'Pick by what you already have.',
    server: {
      title: 'From your server',
      when: 'Your app has its own backend with accounts (Django, Rails, Laravel, Node, Firebase Functions…).',
      pros: [
        'Nothing to release in the stores: it works the day you deploy the server.',
        'The users you already have can be sent too.',
        'Your server knows the truth about payments, refunds and deleted accounts.',
      ],
      sends: 'Users, premium, sources, deleted accounts.',
    },
    app: {
      title: 'From your app',
      when: 'Your app has no backend, or for things that only happen on the phone.',
      pros: [
        'Sessions, crashes and feedback are seen where they happen.',
        'Ready-made SDK for JavaScript and React Native; a few lines for Swift, Kotlin and Flutter.',
      ],
      sends: 'Sessions, crashes, logs, feedback, push tokens, and users when there is no server.',
    },
    both: 'Most apps use both: the server sends users and premium, the app sends sessions, crashes and feedback. Use the same user_id in both.',
    recommended: 'Recommended when you have a server',
  },
  moments: {
    title: '3. What to send and when',
    desc: 'Each row is one moment in your app. Send the call at that moment; everything else follows.',
    colWhen: 'When',
    colCall: 'Call',
    colSend: 'Send',
    colFills: 'Fills',
    server: 'Server',
    app: 'App',
    both: 'Server or app',
    rows: [
      { when: 'An account is created or signs in', call: 'identify', send: 'user_id, email, name, auth_provider, country, language, platform', fills: 'Users', where: 'both' },
      { when: 'The first time you know where the user came from', call: 'identify', send: 'source (instagram, tiktok, store_search, google_ads, referral…), campaign', fills: 'Sources', where: 'both' },
      { when: 'Premium starts, renews, is refunded or ends', call: 'identify', send: 'premium: active, source (store, grant, trial), until', fills: 'Premium users', where: 'server' },
      { when: 'Every few minutes, the users active since last time', call: 'identify/batch', send: 'user_id, last_seen_at', fills: 'Active users', where: 'server' },
      { when: 'The app opens or comes to the front', call: 'events', send: 'session_start', fills: 'Sessions, active users', where: 'app' },
      { when: 'Something fails', call: 'crash, logs', send: 'message, stack_trace / level, message', fills: 'Crashes, Logs', where: 'app' },
      { when: 'The user sends feedback', call: 'feedback', send: 'message, category, rating, email', fills: 'Feedback', where: 'app' },
      { when: 'The user allows notifications', call: 'push-token', send: 'user_id, token (Firebase)', fills: 'Notifications', where: 'app' },
      { when: 'An account is deleted', call: 'delete-user', send: 'user_id, reason', fills: 'Users (deletions and reasons)', where: 'both' },
    ],
  },
  existing: {
    title: '4. The users you already have',
    body: [
      'DevPulse only knows users from the day they are sent. To bring in everyone you already have, send them once from your server with identify/batch, 100 users per request.',
      'Send first_seen_at (when the account was created) and last_seen_at (when it was last used) with each one. Without them every imported user would count as signed up and active today.',
      'At 600 requests a minute per app that is up to 60,000 users a minute. Sending the same users again only updates them.',
    ],
  },
  code: {
    title: 'Code',
    desc: 'The same requests in different languages. The address is already this server’s.',
    copy: 'Copy',
    copied: 'Copied',
    more: 'Every field and endpoint, with Kotlin, Swift and Flutter examples, is in docs/SDK.md in the DevPulse repository.',
  },
  rules: {
    title: 'Rules that save you trouble',
    items: [
      { title: 'user_id is your account id', body: 'Use the id your database gives the account, the same in the app and on the server. Not the e-mail: e-mails change.' },
      { title: 'Times with a time zone', body: 'ISO 8601, for example 2026-12-11T09:30:00+04:00 or …Z.' },
      { title: 'The first source is kept', body: 'Send where the user came from as soon as you know it. A later source does not replace it, so the Sources page stays honest.' },
      { title: 'premium.source', body: 'store: paid in the App Store or Google Play. grant: you gave it for free. trial: a free trial.' },
      { title: 'Never block your app', body: 'Send in the background and ignore errors. A DevPulse outage must not stop a sign-up or a payment; the next sync catches up.' },
      { title: 'Limits', body: '600 requests a minute per app. events, logs and identify/batch take up to 100 items per request.' },
      { title: 'What not to send', body: 'Passwords, card details and the content your users create. Name DevPulse as a processor in your privacy policy, and call delete-user when an account is deleted.' },
    ],
  },
  check: {
    title: '5. Check it works',
    steps: [
      'Send one identify, for example with the cURL example above.',
      'In DevPulse open Applications → your app → SDK: it shows how many users arrived and when the last data came.',
      'Open Users: the user is there. Users, Premium, Sources, Crashes, Logs and Feedback are part of the Pro plan.',
    ],
  },
  faq: {
    title: 'Questions',
    items: [
      { q: 'I connected App Store Connect. Why are there no users?', a: 'The stores report money and downloads, never your accounts. Users come only from identify, sent by your server or your app.' },
      { q: 'Do I have to release a new version of the app?', a: 'Not for users and premium: send those from your server. Sessions, crashes, logs, feedback and push tokens happen on the phone, so those need the app to send them.' },
      { q: 'Can someone steal the key from my app?', a: 'They could only add data to your app, never read it. If that happens, press New key in the app’s SDK section and ship the new key.' },
      { q: 'What happens to a deleted account?', a: 'delete-user erases the name, e-mail, device and push tokens. An anonymous row stays so the deletion and its reason are counted.' },
      { q: 'I use RevenueCat. Do I still send premium?', a: 'RevenueCat fills Revenue and Subscriptions. To see which of your users pay on the Premium page, send premium with identify too.' },
    ],
  },
  final: { title: 'Ready to connect your app?', body: 'Create your account, add your app and copy its key.', cta: 'Get started' },
}

const az: GuideContent = {
  nav: { back: 'Ana səhifə', signIn: 'Daxil ol', start: 'Başla', dashboard: 'Panelə keç', help: 'Kömək' },
  hero: {
    eyebrow: 'Tətbiq developerləri üçün qoşulma bələdçisi',
    title: 'DevPulse istifadəçilərini göstərsin deyə tətbiqinə nə əlavə etməlisən',
    body: 'Gəlir və yükləmələr mağazalardan gəlir, kod lazım deyil. İstifadəçilərin, kimin ödədiyi, haradan gəldikləri, çökmələr və rəylər isə sənin tətbiqində və serverindədir, ona görə onları tətbiqin göndərməlidir. Bu səhifə nəyi, haradan və nə vaxt göndərəcəyini göstərir.',
  },
  toc: {
    overview: 'Hansı səhifəni nə doldurur',
    key: '1. Açarı götür',
    where: '2. Server, yoxsa tətbiq',
    moments: '3. Nəyi, nə vaxt göndərmək',
    existing: '4. Mövcud istifadəçilər',
    code: 'Kod',
    rules: 'Qaydalar',
    check: '5. İşlədiyini yoxla',
    faq: 'Suallar',
  },
  overview: {
    title: 'Hansı səhifəni nə doldurur',
    desc: 'İki növ məlumat var. Mağaza və reklam hesabları yalnız pulu və yükləmələri bilir, sənin hesablarını heç vaxt görmür. İstifadəçilər haqqında hər şey səndən gəlməlidir.',
    colPages: 'Səhifələr',
    colFrom: 'Məlumat haradan gəlir',
    colYou: 'Sən nə edirsən',
    noCode: 'Kodsuz',
    code: 'Kod',
    rows: [
      { pages: 'İdarə paneli, Gəlir, Abunələr, Reklam', from: 'App Store Connect, Google Play, AdMob, RevenueCat, Stripe', you: 'Hesabları İnteqrasiyalar bölməsində qoş. Hər açarın haradan alındığını Kömək səhifəsi göstərir.', code: false },
      { pages: 'İstifadəçilər, Premium istifadəçilər, Mənbələr', from: 'Sənin serverin və ya tətbiqin', you: 'Hər istifadəçini identify ilə göndər: kimdir, ödəyirmi, haradan gəlib.', code: true },
      { pages: 'Çökmələr, Loqlar, Rəylər', from: 'Sənin tətbiqin', you: 'Xətaları, loq sətirlərini və rəy formasını tətbiqdən göndər.', code: true },
      { pages: 'Bildirişlər', from: 'Tətbiqin və Firebase', you: 'Hər cihazın push tokenini göndər və DevPulse-da tətbiqə Firebase açarını əlavə et.', code: true },
    ],
  },
  key: {
    title: '1. Ünvanı və açarı götür',
    steps: [
      'DevPulse-a daxil ol və Tətbiqlər bölməsində tətbiqini əlavə et.',
      'Tətbiqi aç, sonra SDK bölməsinə keç. dpk_ ilə başlayan qəbul açarını kopyala.',
      'Hər sorğu aşağıdakı ünvana gedir, açar X-DevPulse-Key başlığında olur.',
    ],
    endpointLabel: 'Ünvan',
    keyLabel: 'Başlıq',
    keyNote: 'Açar yalnız öz tətbiqinə məlumat əlavə edə bilər, heç nə oxuya bilməz, ona görə tətbiqin içində saxlamaq təhlükəsizdir. Sızsa, Yeni açar düyməsini bas: köhnəsi dərhal işləməz olur.',
  },
  where: {
    title: '2. Serverdən, tətbiqdən və ya hər ikisindən göndər',
    desc: 'Əlində olana görə seç.',
    server: {
      title: 'Serverdən',
      when: 'Tətbiqinin hesabları olan öz backend-i var (Django, Rails, Laravel, Node, Firebase Functions…).',
      pros: [
        'Mağazalarda yeni versiya buraxmaq lazım deyil: serveri yenilədiyin gün işləyir.',
        'Artıq olan istifadəçiləri də göndərmək olur.',
        'Ödənişlər, geri qaytarmalar və silinən hesablar haqqında doğrunu server bilir.',
      ],
      sends: 'İstifadəçilər, premium, mənbələr, silinən hesablar.',
    },
    app: {
      title: 'Tətbiqdən',
      when: 'Tətbiqinin backend-i yoxdur və ya yalnız telefonda baş verən şeylər üçün.',
      pros: [
        'Sessiyalar, çökmələr və rəylər baş verdiyi yerdə görünür.',
        'JavaScript və React Native üçün hazır SDK; Swift, Kotlin və Flutter üçün bir neçə sətir.',
      ],
      sends: 'Sessiyalar, çökmələr, loqlar, rəylər, push tokenləri, server yoxdursa istifadəçilər də.',
    },
    both: 'Əksər tətbiqlər hər ikisini işlədir: server istifadəçiləri və premiumu, tətbiq isə sessiyaları, çökmələri və rəyləri göndərir. Hər ikisində eyni user_id istifadə et.',
    recommended: 'Serverin varsa tövsiyə olunur',
  },
  moments: {
    title: '3. Nəyi və nə vaxt göndərmək',
    desc: 'Hər sətir tətbiqində bir andır. Sorğunu o anda göndər, qalanı özü gəlir.',
    colWhen: 'Nə vaxt',
    colCall: 'Sorğu',
    colSend: 'Nə göndərmək',
    colFills: 'Doldurur',
    server: 'Server',
    app: 'Tətbiq',
    both: 'Server və ya tətbiq',
    rows: [
      { when: 'Hesab yaradılanda və ya daxil olanda', call: 'identify', send: 'user_id, email, name, auth_provider, country, language, platform', fills: 'İstifadəçilər', where: 'both' },
      { when: 'İstifadəçinin haradan gəldiyini ilk dəfə biləndə', call: 'identify', send: 'source (instagram, tiktok, store_search, google_ads, referral…), campaign', fills: 'Mənbələr', where: 'both' },
      { when: 'Premium başlayanda, yenilənəndə, geri qaytarılanda və ya bitəndə', call: 'identify', send: 'premium: active, source (store, grant, trial), until', fills: 'Premium istifadəçilər', where: 'server' },
      { when: 'Bir neçə dəqiqədən bir, son dəfədən bəri aktiv olanlar', call: 'identify/batch', send: 'user_id, last_seen_at', fills: 'Aktiv istifadəçilər', where: 'server' },
      { when: 'Tətbiq açılanda və ya önə gələndə', call: 'events', send: 'session_start', fills: 'Sessiyalar, aktiv istifadəçilər', where: 'app' },
      { when: 'Nəsə xəta verəndə', call: 'crash, logs', send: 'message, stack_trace / level, message', fills: 'Çökmələr, Loqlar', where: 'app' },
      { when: 'İstifadəçi rəy göndərəndə', call: 'feedback', send: 'message, category, rating, email', fills: 'Rəylər', where: 'app' },
      { when: 'İstifadəçi bildirişlərə icazə verəndə', call: 'push-token', send: 'user_id, token (Firebase)', fills: 'Bildirişlər', where: 'app' },
      { when: 'Hesab silinəndə', call: 'delete-user', send: 'user_id, reason', fills: 'İstifadəçilər (silinmələr və səbəbləri)', where: 'both' },
    ],
  },
  existing: {
    title: '4. Artıq olan istifadəçilər',
    body: [
      'DevPulse istifadəçini yalnız göndərildiyi gündən tanıyır. Mövcud hamını gətirmək üçün onları serverindən bir dəfə identify/batch ilə göndər, hər sorğuda 100 istifadəçi.',
      'Hər biri ilə first_seen_at (hesabın yaradıldığı vaxt) və last_seen_at (son istifadə vaxtı) göndər. Bunlarsız köçürülən hər kəs bu gün qeydiyyatdan keçmiş və aktiv sayılardı.',
      'Tətbiq başına dəqiqədə 600 sorğu ilə bu, dəqiqədə 60 000 istifadəçiyə qədərdir. Eyni istifadəçiləri yenidən göndərmək onları sadəcə yeniləyir.',
    ],
  },
  code: {
    title: 'Kod',
    desc: 'Eyni sorğular müxtəlif dillərdə. Ünvan artıq bu serverinkidir.',
    copy: 'Kopyala',
    copied: 'Kopyalandı',
    more: 'Bütün sahələr və sorğular, Kotlin, Swift və Flutter nümunələri ilə, DevPulse repo-sundakı docs/SDK.md faylındadır.',
  },
  rules: {
    title: 'Baş ağrısından qurtaran qaydalar',
    items: [
      { title: 'user_id sənin hesab ID-ndir', body: 'Bazanın hesaba verdiyi ID-ni işlət, tətbiqdə də, serverdə də eyni. E-poçtu yox: e-poçt dəyişir.' },
      { title: 'Vaxtlar saat qurşağı ilə', body: 'ISO 8601, məsələn 2026-12-11T09:30:00+04:00 və ya …Z.' },
      { title: 'İlk mənbə saxlanılır', body: 'İstifadəçinin haradan gəldiyini bilən kimi göndər. Sonrakı mənbə onu əvəz etmir, Mənbələr səhifəsi düzgün qalır.' },
      { title: 'premium.source', body: 'store: App Store və ya Google Play-də ödəyib. grant: sən pulsuz vermisən. trial: pulsuz sınaq.' },
      { title: 'Tətbiqini heç vaxt dayandırma', body: 'Arxa planda göndər və xətaları nəzərə alma. DevPulse işləməsə də qeydiyyat və ödəniş dayanmamalıdır; növbəti sinxronizasiya çatışmayanı göndərir.' },
      { title: 'Limitlər', body: 'Tətbiq başına dəqiqədə 600 sorğu. events, logs və identify/batch bir sorğuda 100-ə qədər element qəbul edir.' },
      { title: 'Nəyi göndərməmək', body: 'Parolları, kart məlumatlarını və istifadəçilərin yaratdığı məzmunu. Məxfilik siyasətində DevPulse-u emalçı kimi qeyd et, hesab silinəndə delete-user göndər.' },
    ],
  },
  check: {
    title: '5. İşlədiyini yoxla',
    steps: [
      'Bir identify göndər, məsələn yuxarıdakı cURL nümunəsi ilə.',
      'DevPulse-da Tətbiqlər → tətbiqin → SDK bölməsini aç: neçə istifadəçinin gəldiyini və son məlumatın nə vaxt gəldiyini göstərir.',
      'İstifadəçilər səhifəsini aç: istifadəçi oradadır. İstifadəçilər, Premium, Mənbələr, Çökmələr, Loqlar və Rəylər Pro planına daxildir.',
    ],
  },
  faq: {
    title: 'Suallar',
    items: [
      { q: 'App Store Connect-i qoşdum. Niyə istifadəçilər yoxdur?', a: 'Mağazalar pulu və yükləmələri bildirir, sənin hesablarını heç vaxt. İstifadəçilər yalnız serverinin və ya tətbiqinin göndərdiyi identify ilə gəlir.' },
      { q: 'Tətbiqin yeni versiyasını buraxmalıyam?', a: 'İstifadəçilər və premium üçün yox: onları serverdən göndər. Sessiyalar, çökmələr, loqlar, rəylər və push tokenləri telefonda baş verir, onları tətbiq göndərməlidir.' },
      { q: 'Kimsə açarı tətbiqimdən oğurlaya bilər?', a: 'Yalnız tətbiqinə məlumat əlavə edə bilər, heç nə oxuya bilməz. Belə olsa, SDK bölməsində Yeni açar düyməsini bas və yeni açarı tətbiqə qoy.' },
      { q: 'Silinən hesaba nə olur?', a: 'delete-user adı, e-poçtu, cihazı və push tokenlərini silir. Silinmə və səbəbi sayılsın deyə anonim bir sətir qalır.' },
      { q: 'RevenueCat işlədirəm. Premiumu yenə göndərməliyəm?', a: 'RevenueCat Gəlir və Abunələr səhifələrini doldurur. Premium səhifəsində hansı istifadəçilərinin ödədiyini görmək üçün premiumu identify ilə də göndər.' },
    ],
  },
  final: { title: 'Tətbiqini qoşmağa hazırsan?', body: 'Hesab yarat, tətbiqini əlavə et və açarını kopyala.', cta: 'Başla' },
}

const BY_LANG: Record<string, GuideContent> = { en, az }

export function guideFor(code: string): GuideContent {
  return BY_LANG[code] ?? en
}

/** The samples, by tab. `{endpoint}` is this server's /api/ingest/v1 address. */
export const GUIDE_CODE: { id: string; label: string; code: string }[] = [
  {
    id: 'curl',
    label: 'cURL',
    code: `curl -X POST {endpoint}/identify \\
  -H "Content-Type: application/json" \\
  -H "X-DevPulse-Key: dpk_…" \\
  -d '{
    "user_id": "42",
    "email": "ali@example.com",
    "platform": "ios",
    "country": "AZ",
    "source": "instagram",
    "premium": {"active": true, "source": "store", "until": "2027-01-11T00:00:00Z"}
  }'`,
  },
  {
    id: 'python',
    label: 'Python (server)',
    code: `import requests

DEVPULSE = "{endpoint}"
HEADERS = {"X-DevPulse-Key": "dpk_…"}   # keep it in your server's settings


def to_devpulse(user):
    return {
        "user_id": str(user.id),                       # your id, not the e-mail
        "email": user.email,
        "name": user.full_name,
        "auth_provider": user.provider,                # google, apple, email
        "country": user.country,                       # 2 letters
        "platform": user.platform,                     # ios, android, web
        "first_seen_at": user.created_at.isoformat(),  # with the time zone
        "last_seen_at": user.last_active_at.isoformat(),
        "premium": {
            "active": user.is_premium,
            "source": "store",                         # store, grant, trial
            "until": user.premium_until.isoformat() if user.premium_until else None,
        },
    }


def send_users(users):
    """On sign-up, on a payment change, every few minutes for active users,
    and once for everyone you already have. 100 per request."""
    for i in range(0, len(users), 100):
        batch = [to_devpulse(u) for u in users[i:i + 100]]
        requests.post(f"{DEVPULSE}/identify/batch", json={"users": batch},
                      headers=HEADERS, timeout=10).raise_for_status()


def account_deleted(user_id, reason=""):
    # reason: not_using, missing_feature, bugs, hard_to_use, too_expensive,
    #         other_app, privacy, new_account, other
    requests.post(f"{DEVPULSE}/delete-user", headers=HEADERS, timeout=10,
                  json={"user_id": str(user_id), "reason": reason})`,
  },
  {
    id: 'node',
    label: 'Node.js (server)',
    code: `const DEVPULSE = '{endpoint}'
const KEY = process.env.DEVPULSE_KEY // dpk_…

async function devpulse(path, body) {
  try {
    await fetch(\`\${DEVPULSE}/\${path}\`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-DevPulse-Key': KEY },
      body: JSON.stringify(body),
    })
  } catch {
    // never let analytics break a sign-up or a payment
  }
}

// On sign-up and sign-in
await devpulse('identify', {
  user_id: String(user.id),
  email: user.email,
  platform: 'android',
  first_seen_at: user.createdAt.toISOString(),
})

// When a subscription starts or ends (e.g. in your store webhook)
await devpulse('identify', {
  user_id: String(user.id),
  premium: { active: true, source: 'store', until: sub.expiresAt.toISOString() },
})

// When the account is deleted
await devpulse('delete-user', { user_id: String(user.id), reason: 'not_using' })`,
  },
  {
    id: 'js',
    label: 'React Native / JS (app)',
    code: `// Copy sdk/js/devpulse.ts from the DevPulse repository into your app.
import { DevPulse } from './devpulse'

const devpulse = new DevPulse({
  endpoint: '{endpoint}',
  key: 'dpk_…',
  platform: Platform.OS === 'ios' ? 'ios' : 'android',
  appVersion: '1.4.0',
})

// After sign-in (the same id your server uses)
devpulse.identify(String(user.id), { email: user.email, source: 'instagram' })

// When the app opens or comes back to the front
devpulse.track('session_start')

// Errors, logs and feedback
devpulse.crash(error)
devpulse.log('error', 'Upload failed', { context: 'upload' })
devpulse.feedback('The app freezes', { category: 'bug', rating: 2 })

// On sign-out
devpulse.reset()`,
  },
  {
    id: 'swift',
    label: 'Swift (iOS)',
    code: `func devpulse(_ path: String, _ body: [String: Any]) {
    var payload = body
    payload["user_id"] = userId
    payload["platform"] = "ios"
    payload["app_version"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"]
    var req = URLRequest(url: URL(string: "{endpoint}/\\(path)")!)
    req.httpMethod = "POST"
    req.setValue("application/json", forHTTPHeaderField: "Content-Type")
    req.setValue("dpk_…", forHTTPHeaderField: "X-DevPulse-Key")
    req.httpBody = try? JSONSerialization.data(withJSONObject: payload)
    URLSession.shared.dataTask(with: req).resume()
}

devpulse("identify", ["email": email])
devpulse("events", ["events": [["name": "session_start"]]])`,
  },
  {
    id: 'kotlin',
    label: 'Kotlin (Android)',
    code: `val json = "application/json".toMediaType()

fun devpulse(path: String, body: JSONObject) {
    body.put("user_id", userId).put("platform", "android")
        .put("app_version", BuildConfig.VERSION_NAME)
    val req = Request.Builder().url("{endpoint}/$path")
        .header("X-DevPulse-Key", "dpk_…")
        .post(body.toString().toRequestBody(json)).build()
    client.newCall(req).enqueue(object : Callback {
        override fun onFailure(call: Call, e: IOException) {}
        override fun onResponse(call: Call, response: Response) { response.close() }
    })
}

devpulse("identify", JSONObject().put("email", user.email))
devpulse("events", JSONObject().put("events",
    JSONArray().put(JSONObject().put("name", "session_start"))))`,
  },
]
