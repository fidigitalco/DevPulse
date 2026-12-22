import { SDK_CODE } from './en'
import type { HelpContent } from './types'

// Provayder konsollarındakı menyu adları (App Store Connect, Google Cloud, Play Console…) orijinal
// ingiliscə saxlanılıb, çünki həmin ekranlarda istifadəçi onları məhz belə görür.

const INTEGRATIONS = 'İnteqrasiyalar → provayder kartı → Qoş'
const SDK_PLACE = 'Tətbiqlər → tətbiqiniz → SDK (ingest açarı), sonra tətbiqinizdəki SDK çağırışları'

const az: HelpContent = {
  onboarding: {
    title: 'DevPulse-u qur',
    progress: '{done} / {total} tamamlandı',
    hide: 'Gizlət',
    done: 'Tamamlandı',
    steps: {
      app: { title: 'Tətbiqini əlavə et', body: 'Ad, platformalar və bundle ID.', action: 'Tətbiq əlavə et' },
      integration: { title: 'Mağaza və ya reklam hesabını qoş', body: 'App Store, Google Play, AdMob, RevenueCat və ya Stripe.', action: 'Qoş' },
      sdk: { title: 'SDK-dan məlumat al', body: 'İstifadəçilər, mənbələr, çökmələr, loqlar və rəylər.', action: 'Açarı al' },
      alerts: { title: 'E-poçt xəbərdarlıqlarını aç', body: 'Həftəlik xülasə, kəskin dəyişikliklər və sinxronizasiya xətaları.', action: 'Ayarları aç' },
    },
    real: {
      title: 'Real məlumatların gəldi',
      body: '{providers} sinxronlaşdı. Bundan sonra idarə paneli sənin öz rəqəmlərini göstərir və hər gün yenilənir.',
      records: 'Son sinxronizasiyada {n} qeyd idxal olundu.',
      demoLeft: 'Demo tətbiqlər hələ də sənin rəqəmlərinə qarışıb. Yalnız öz məlumatlarını görmək üçün onları sil.',
      memberNote: 'Demo məlumatları silmək üçün iş sahəsinin sahibinə müraciət et (Ayarlar bölməsi).',
      removeDemo: 'Demo məlumatları sil',
      keep: 'Hələlik saxla',
      removed: 'Demo məlumatlar silindi',
      open: 'Panelimə bax',
    },
  },
  ui: {
    pageTitle: 'Kömək və bələdçi',
    pageDesc: 'Hər səhifə nə göstərir, məlumat haradan gəlir, hansı açar haradan alınır və haraya yazılır',
    startTour: 'Turu başlat',
    videoTitle: 'Video təqdimat',
    videoNone: 'İnterfeysdə iki dəqiqəlik tura başlayın və ya aşağıdakı bələdçini oxuyun.',
    setupTitle: 'Başlanğıc',
    setupDesc: 'Demo məlumatlardan öz rəqəmlərinizə dörd addım.',
    pagesTitle: 'Səhifələr',
    pagesDesc: 'Hər səhifə nə üçündür və ona nə lazımdır.',
    whatIsHere: 'Burada nə var',
    dataFrom: 'Məlumat haradan gəlir',
    colSource: 'Mənbə',
    colNeeds: 'Nə lazımdır',
    colWhereGet: 'Haradan alınır',
    colWhereAdd: 'Haraya əlavə olunur',
    proBadge: 'Pro',
    keysTitle: 'Açarlar və API-lər',
    keysDesc:
      'Bütün provayder açarları İnteqrasiyalar səhifəsinə yazılır. Açar provayderdə yoxlanılır, öz serverinizdə şifrələnmiş saxlanılır və bir daha göstərilmir. Yalnız oxuma icazəsi olan açarlar kifayətdir.',
    feeds: 'Doldurduğu səhifələr',
    youNeed: 'Lazım olanlar',
    howToGet: 'Necə almaq olar',
    pasteIn: 'Haraya yazılır',
    docs: 'Provayder sənədləri',
    sdkTitle: 'DevPulse SDK (tətbiqinizdəki kod)',
    guideLink: 'Addım-addım bələdçi: tətbiqinizdən və ya serverinizdən nəyi, nə vaxt göndərmək',
    sdkDesc:
      'Auditoriya və keyfiyyət səhifələrini mağazalar yox, sizin tətbiqiniz doldurur. Hər tətbiqin ingest açarı var. Bu açar yalnız məlumat əlavə edə bilir, ona görə tətbiqin içində saxlamaq təhlükəsizdir.',
    envTitle: 'Server ayarları (backend/.env)',
    envDesc:
      'Bunlar brauzerdə yox, serverdə təyin olunur: lokal işlədəndə backend/.env faylında, hostinqdə isə panelin mühit dəyişənlərində (Docker, Coolify, Dokploy). Dəyişdikdən sonra API-ni yenidən başladın.',
    colVariable: 'Dəyişən',
    colPurpose: 'Nə edir',
    faqTitle: 'Tez-tez verilən suallar',
    faqSearch: 'Suallarda axtar',
    faqEmpty: 'Uyğun sual tapılmadı. Başqa söz yoxlayın.',
    pageHelp: 'Bu səhifə haqqında',
    openFullHelp: 'Tam bələdçini aç',
    noPageHelp: 'Bu səhifə üçün hələ bələdçi yoxdur.',
    tourNext: 'Növbəti',
    tourBack: 'Geri',
    tourSkip: 'Turu keç',
    tourDone: 'Hazırdır',
    tourStepOf: '{n} / {total}',
    onThisPage: 'Bu səhifədə',
    copyCode: 'Kopyala',
    copied: 'Kopyalandı',
    openPage: 'Səhifəni aç',
  },

  tour: [
    {
      title: 'DevPulse-a xoş gəlmisiniz',
      body: 'DevPulse bütün tətbiqlərinizin gəlirini, abunələrini, reklamını və istifadəçilərini bir yerdə toplayır: App Store, Google Play, AdMob, RevenueCat, Stripe və öz tətbiqiniz. Bu qısa tur hər şeyin harada olduğunu göstərir. Hesablarınızı qoşana qədər səhifələrdə aydın işarələnmiş demo məlumatlar görünür.',
    },
    {
      target: 'nav.overview',
      title: 'İdarə paneli',
      body: 'Gündəlik başlanğıc nöqtəniz: bütün tətbiqlər üzrə ümumi və xalis gəlir, MRR, reklam gəliri və trend.',
    },
    {
      target: 'nav.analytics',
      title: 'Pul analitikası',
      body: 'Gəlir (ümumi, geri qaytarmalar, komissiyalar, xalis), Abunələr (MRR, churn), Reklam (AdMob eCPM, CTR) və nəyin dəyişdiyini göstərən Təhlillər. Bunlar qoşduğunuz mağaza və reklam hesablarından gəlir.',
    },
    {
      target: 'nav.audience',
      title: 'Auditoriya (Pro)',
      body: 'İstifadəçilər, Premium istifadəçilər, Mənbələr və push Bildirişlər. Mağazalar bu məlumatı vermir, ona görə o, tətbiqinizdəki DevPulse SDK-dan gəlir.',
    },
    {
      target: 'nav.quality',
      title: 'Keyfiyyət (Pro)',
      body: 'Rəylər, Çökmələr və Loqlar. Bunları da tətbiqiniz eyni SDK ilə göndərir.',
    },
    {
      target: 'nav.workspace',
      title: 'Buradan başlayın',
      body: 'Tətbiqlərinizi "Tətbiqlər" bölməsinə əlavə edin. App Store Connect, Google Play, AdMob, RevenueCat və ya Stripe-ı "İnteqrasiyalar"da qoşun. Dil, mövzu və e-poçt xəbərdarlıqlarını "Ayarlar"da seçin.',
    },
    {
      target: 'filters',
      title: 'Filtrlər',
      body: 'Tətbiq və tarix aralığı seçin. Səhifədəki bütün rəqəmlər bu seçimə uyğunlaşır və eyni uzunluqda əvvəlki dövrlə müqayisə olunur.',
    },
    {
      target: 'page-help',
      title: 'Hər səhifədə kömək',
      body: 'Bu düymə olduğunuz səhifəni izah edir: nə göstərir, məlumat haradan gəlir və hansı açar lazımdır.',
    },
    {
      target: 'nav.help',
      title: 'Bələdçi və FAQ',
      body: 'Tam bələdçi: hər açar və onu haradan almaq, SDK kodu, server ayarları və tez-tez verilən suallar. Bu turu oradan yenidən başlada bilərsiniz.',
    },
  ],

  setup: [
    {
      title: '1. Tətbiqlərinizi əlavə edin',
      body: 'Ad, platformalar və bundle ID. Mağaza məlumatları sonra bunlara bağlanır.',
      to: '/applications',
      action: 'Tətbiqləri aç',
    },
    {
      title: '2. Mağaza və reklam hesablarını qoşun',
      body: 'App Store Connect, Google Play, AdMob, RevenueCat, Stripe. Yalnız oxuma açarları. İlk sinxronizasiya 90 günü yükləyir.',
      to: '/integrations',
      action: 'İnteqrasiyaları aç',
    },
    {
      title: '3. SDK-nı tətbiqinizə əlavə edin',
      body: 'Ingest açarını və kodu Tətbiqlər → tətbiq → SDK bölməsindən kopyalayın. SDK İstifadəçilər, Premium, Mənbələr, Rəylər, Çökmələr və Loqlar səhifələrini doldurur.',
      to: '/applications',
      action: 'Ingest açarını al',
    },
    {
      title: '4. Xəbərdarlıqları açın',
      body: 'Həftəlik xülasə, gəlirdəki kəskin dəyişikliklər və sinxronizasiya xətaları e-poçtla gəlir. Bunun üçün serverdə SMTP lazımdır.',
      to: '/settings',
      action: 'Ayarları aç',
    },
  ],

  pages: [
    {
      path: '/',
      title: 'İdarə paneli',
      what: 'Bütün tətbiqlərinizin necə qazandığının bir ekranda xülasəsi: gəlir artırmı və haradan gəlir.',
      contains: [
        'Əsas göstəricilər: ümumi gəlir, xalis gəlir, MRR, aktiv abunələr, reklam gəliri, əvvəlki dövrə nisbətən artım',
        'Gündəlik, həftəlik və ya aylıq gəlir trendi',
        'Mənbəyə (mağaza, reklam, Stripe) və tətbiqə görə gəlir',
      ],
      data: [
        {
          source: 'Mağazalar, veb ödənişlər və reklam şəbəkələri',
          needs: 'Yalnız oxuma API açarları (bax: Açarlar və API-lər)',
          whereGet: 'Hər provayderin öz konsolu',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'RevenueCat (istəyə görə)',
          needs: 'Secret API key v2 + Project ID',
          whereGet: 'RevenueCat → Project settings → API keys',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/revenue',
      title: 'Gəlir',
      what: 'Pul haradan gəlir və mağazalar nə qədərini saxlayır.',
      contains: [
        'Ümumi → geri qaytarmalar → komissiyalar → xalis gəlir diaqramı',
        'Mağazaya və tətbiqə görə gəlir',
        'Abunələr, birdəfəlik alışlar və reklam müqayisəsi',
      ],
      data: [
        {
          source: 'App Store Connect',
          needs: 'Issuer ID, Key ID, .p8 açar faylı, vendor nömrəsi',
          whereGet: 'App Store Connect → Users and Access → Integrations → App Store Connect API',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Google Play Console',
          needs: 'Service account JSON açarı + Cloud Storage bucket ID (pubsite_prod_rev_…)',
          whereGet: 'Google Cloud Console (service account) + Play Console → Download reports → Financial',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Stripe',
          needs: 'Restricted API key (rk_live_…)',
          whereGet: 'Stripe Dashboard → Developers → API keys → Create restricted key',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/subscriptions',
      title: 'Abunələr',
      what: 'Təkrarlanan gəlirin vəziyyəti: artım, ləğvetmələr və bir abunəçinin dəyəri.',
      contains: ['MRR və ARR', 'Aktiv, yeni və ləğv olunmuş abunələr', '30 günlük churn və ARPU'],
      data: [
        {
          source: 'App Store Connect / Google Play / Stripe',
          needs: 'Gəlir səhifəsi ilə eyni açarlar',
          whereGet: 'Bax: Açarlar və API-lər',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'RevenueCat',
          needs: 'Secret API key v2 (sk_…, yalnız oxuma) + Project ID (proj…)',
          whereGet: 'RevenueCat → Project settings → API keys',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/advertising',
      title: 'Reklam',
      what: 'Tətbiqdaxili reklamın nə qədər qazandırdığı və necə işlədiyi.',
      contains: ['Təxmini qazanc', 'Göstərişlər, kliklər, CTR', 'Tətbiqlər üzrə eCPM'],
      data: [
        {
          source: 'AdMob',
          needs: 'OAuth client ID + client secret, refresh token, Publisher ID (pub-…)',
          whereGet: 'Google Cloud Console (AdMob API + OAuth client), OAuth Playground (refresh token), AdMob → Settings',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/ad-spend',
      title: 'Reklam xərci',
      pro: true,
      what: 'Reklamın neçəyə başa gəldiyi və ondan sonra gəlirinizdən nə qaldığı. Reklam xərcindən sonra = xalis gəlir − reklam xərci; bu, xalis mənfəət deyil.',
      contains: ['Reklam xərci, ondan sonra qalan məbləğ, ümumi ROAS, quraşdırma dəyəri', 'Kanal, tətbiq və kampaniya üzrə xərc', 'İnteqrasiyası olmayan kanallar üçün əl ilə daxiletmə və CSV yükləmə'],
      data: [
        {
          source: 'Apple Ads, Google Ads, Meta Ads',
          needs: 'Yalnız oxuma API girişi',
          whereGet: 'Bax: Açarlar və API-lər',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Digər kanallar',
          needs: 'Məbləğ və ya tarix və xərc sütunları olan CSV',
          whereGet: 'Reklam panelinin ixrac faylı',
          whereAdd: 'Reklam xərci → Xərc əlavə et / CSV yüklə',
        },
      ],
    },
    {
      path: '/insights',
      title: 'Təhlillər',
      what: 'Əvvəlki dövrlə müqayisədə nəyin dəyişdiyini sadə dillə izah edir. Qrafikləri özünüz araşdırmağa ehtiyac qalmır.',
      contains: ['Gəlirin artması və ya azalması, bir tətbiqdən asılılıq', 'Artan ləğvetmələr, geri qaytarma faizi', 'Reklam gəliri və MRR dəyişiklikləri, ən sürətlə böyüyən tətbiq'],
      data: [
        {
          source: 'Daxili qaydalar (standart)',
          needs: 'Heç nə. Artıq olan məlumatlarla işləyir',
          whereGet: '—',
          whereAdd: '—',
        },
        {
          source: 'Süni intellekt təhlilləri (istəyə görə)',
          needs: 'Anthropic API açarı',
          whereGet: 'console.anthropic.com → API keys (ödənişli API)',
          whereAdd: 'Server: backend/.env faylında INSIGHTS_PROVIDER=anthropic və ANTHROPIC_API_KEY',
        },
      ],
    },
    {
      path: '/users',
      title: 'İstifadəçilər',
      pro: true,
      what: 'Tətbiqlərinizdən istifadə edən insanlar: kimdir, necə daxil olub, sonuncu dəfə nə vaxt aktiv olub.',
      contains: ['Axtarış və filtrlə istifadəçi siyahısı', 'Ölkə, dil, cihaz, tətbiq versiyası', 'Hadisələrlə profil, şəxsi məlumatları silmək'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'Ingest açarı (dpk_…) + identify() və track("session_start") çağırışları',
          whereGet: 'Tətbiqlər → tətbiqiniz → SDK',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/premium',
      title: 'Premium istifadəçilər',
      pro: true,
      what: 'Kim ödəyir, kim sınaq müddətindədir və kimin girişi tezliklə bitir.',
      contains: ['Ödəyən, sınaq və hədiyyə girişli istifadəçilər', 'Girişi tezliklə bitənlər', 'Ödənişli konversiya: yalnız mağaza abunəçiləri, sınaq və hədiyyə girişi sayılmır'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'identify() içində premium: { active, source: store | trial | grant, until }',
          whereGet: 'Abunə vəziyyətini tətbiqiniz bilir (StoreKit, Play Billing, RevenueCat)',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/sources',
      title: 'Mənbələr',
      pro: true,
      what: 'Yeni istifadəçilər haradan gəlir və hansı kanallar onları saxlayır və ödənişliyə çevirir.',
      contains: ['Kanallara görə yeni istifadəçilər (Instagram, TikTok, mağaza axtarışı, reklam, referal…)', 'Hər kanal üzrə saxlanma və premiuma keçid'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'identify() içində source və campaign (ilk dəyər saxlanılır)',
          whereGet: 'Quraşdırma mənbəyiniz: UTM link, referal kodu, onboarding sualı',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/push',
      title: 'Bildirişlər',
      pro: true,
      what: 'Hamıya, premium, pulsuz və ya passiv istifadəçilərə push bildiriş göndərin.',
      contains: ['Bildiriş yazmaq və göndərmək', 'Auditoriya seçimi', 'Göndərmə tarixçəsi'],
      data: [
        {
          source: 'Firebase Cloud Messaging',
          needs: 'Firebase service account JSON',
          whereGet: 'Firebase console → Project settings → Service accounts → Generate new private key',
          whereAdd: 'Tətbiqlər → tətbiqiniz → SDK → Push bildirişləri',
        },
        {
          source: 'DevPulse SDK',
          needs: 'İstifadəçi bildirişə icazə verdikdən sonra FCM tokeni /push-token ünvanına göndərilir',
          whereGet: 'Tətbiqinizdəki Firebase Messaging SDK',
          whereAdd: 'Tətbiqinizin kodu',
        },
      ],
    },
    {
      path: '/reviews',
      title: 'Mağaza rəyləri',
      pro: true,
      what: 'İnsanların mağazalarda tətbiqləriniz haqqında yazdıqları və cavablarınız.',
      contains: ['Orta reytinq və reytinqlərin bölgüsü', 'Reytinq, mağaza və cavabsızlar üzrə filtr', 'DevPulse-dan cavab yazmaq (iş sahəsinin sahibi)'],
      data: [
        {
          source: 'App Store Connect',
          needs: 'Eyni API açarı, App Manager və ya Customer Support rolu ilə',
          whereGet: 'App Store Connect → Users and Access → Integrations',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Google Play Console',
          needs: 'Aktiv Google Play Android Developer API + “Reply to reviews” icazəsi',
          whereGet: 'Google Cloud Console, Play Console → Users and permissions',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/feedback',
      title: 'Rəylər',
      pro: true,
      what: 'Tətbiqin içindən göndərilən xəta bildirişləri, ideyalar və qiymətləndirmələr.',
      contains: ['Kateqoriyaya görə mesajlar: xəta, ideya, sual, tərif', '1–5 qiymətləndirmə', 'İstifadəçi e-poçt yazıbsa, cavab vermək'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'feedback(message, { category, rating, email })',
          whereGet: 'Tətbiqinizdəki rəy forması',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/crashes',
      title: 'Çökmələr',
      pro: true,
      what: 'Çökmələr və kritik xətalar, səbəbə görə qruplaşdırılmış.',
      contains: ['Say və təsirlənən istifadəçilərlə çökmə qrupları', 'Stack trace, cihaz, tətbiq versiyası', 'Həll edildi kimi işarələmək; təkrarlansa yenidən açılır'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'Qlobal xəta idarəedicisindən crash(error) çağırışı',
          whereGet: 'Tətbiqinizin xəta idarəedicisi (ErrorUtils, Thread handler, FlutterError.onError)',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/logs',
      title: 'Loqlar',
      pro: true,
      what: 'Tətbiqlərinizin göndərdiyi loq sətirləri. Ən yenisi yuxarıda, 30 gün saxlanılır.',
      contains: ['Səviyyə, tətbiq və mətnə görə filtr', 'Hər sətrin konteksti və məlumatı'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'log(level, message, { context, data })',
          whereGet: 'Tətbiqinizin kodu',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/applications',
      title: 'Tətbiqlər',
      what: 'DevPulse-un izlədiyi tətbiqlər. Mağaza məlumatları bunlara bağlanır, hər birinin öz SDK açarı var.',
      contains: ['Tətbiq əlavə etmək, redaktə etmək, arxivləmək', 'Hər tətbiq üzrə gəlir və göstəricilər', 'SDK bölməsi: ingest açarı, hazır kod, push ayarları'],
      data: [
        {
          source: 'Siz',
          needs: 'Ad, platformalar, kateqoriya, bundle ID (məs. com.company.app)',
          whereGet: 'Xcode / Android layihəniz',
          whereAdd: 'Tətbiqlər → Tətbiq əlavə et',
        },
      ],
    },
    {
      path: '/integrations',
      title: 'İnteqrasiyalar',
      what: 'DevPulse mağaza, abunə və reklam məlumatlarını buradan alır. Qoşmaq, yenidən sinxronlaşdırmaq, ayırmaq və ya demo rejimi.',
      contains: ['Hər provayder üçün status və son sinxronizasiya ilə kart', 'Yalnız oxuma açarları ilə qoşulma', 'Provayderdəki tətbiqi DevPulse tətbiqinə bağlamaq', 'Alınan, idxal olunan və ötürülən dublikat qeydlərin sayı'],
      data: [
        {
          source: '12 provayderin hamısı',
          needs: 'Aşağıdakı "Açarlar və API-lər" bölməsinə baxın',
          whereGet: 'Hər provayderin öz konsolu',
          whereAdd: 'Bu səhifə (yalnız iş sahəsinin sahibi)',
        },
      ],
    },
    {
      path: '/settings',
      title: 'Ayarlar',
      what: 'Profiliniz, iş sahəniz, planınız və seçimləriniz.',
      contains: ['Ad, şifrə, dil, mövzu', 'E-poçt xəbərdarlıqları: həftəlik xülasə, kəskin dəyişikliklər, sinxronizasiya xətaları', 'Plan və ödəniş, demo məlumatlar'],
      data: [
        {
          source: 'SMTP (e-poçt üçün)',
          needs: 'SMTP host, port, istifadəçi, şifrə, göndərən ünvan',
          whereGet: 'E-poçt provayderiniz (çoxunun pulsuz planı var)',
          whereAdd: 'Server: backend/.env faylında SMTP_*',
        },
        {
          source: 'Stripe Billing (Pro plan satmaq üçün, istəyə görə)',
          needs: 'Secret key, price ID, webhook secret',
          whereGet: 'Stripe Dashboard → Products / Developers → Webhooks',
          whereAdd: 'Server: backend/.env faylında BILLING_STRIPE_*',
        },
      ],
    },
  ],

  credentials: [
    {
      id: 'app_store_connect',
      name: 'App Store Connect',
      feeds: 'İdarə paneli, Gəlir, Abunələr (iOS / macOS)',
      needs: ['Issuer ID', 'Key ID', '.p8 açar faylı (BEGIN/END sətirləri ilə birlikdə bütöv)', 'Vendor nömrəsi'],
      steps: [
        'App Store Connect → Users and Access → Integrations → App Store Connect API → Team Keys → yeni açar yaradın. Admin rolu hər şeyi verir (mağaza səhifəsi analitikası da daxil). Satış və abunələr üçün Finance və ya Sales kifayətdir.',
        'Issuer ID-ni (siyahının üstündə) və Key ID-ni kopyalayın. .p8 faylını yükləyin: onu yalnız bir dəfə yükləmək olur.',
        'Payments and Financial Reports → vendor nömrəsi yuxarı sol küncdədir.',
      ],
      whereAdd: 'İnteqrasiyalar → App Store Connect → Qoş',
      note: 'Gündəlik hesabatlar növbəti gün çıxır (Sakit okean vaxtı ilə). İlk sinxronizasiya 90 günü yükləyir və bir neçə dəqiqə çəkir.',
    },
    {
      id: 'google_play_console',
      name: 'Google Play Console',
      feeds: 'İdarə paneli, Gəlir, Abunələr (Android)',
      needs: ['Service account JSON açarı', 'Cloud Storage bucket ID (pubsite_prod_rev_…)'],
      steps: [
        'Google Cloud Console → IAM & Admin → Service accounts → yeni hesab yaradın → Keys → Add key → JSON. Faylı yükləyin.',
        'Play Console → Users and permissions → Invite new users → service account-un e-poçtu → "View app information and download bulk reports" və "View financial data" icazələri.',
        'Play Console → Download reports → Financial → Copy Cloud Storage URI (gs://pubsite_prod_rev_…).',
      ],
      whereAdd: 'İnteqrasiyalar → Google Play Console → Qoş',
      note: 'Yeni service account-un bucket-i oxuya bilməsi 24–48 saat çəkə bilər. O vaxta qədər 403 xətası normaldır: gözləyin və yenidən cəhd edin.',
    },
    {
      id: 'admob',
      name: 'AdMob',
      feeds: 'İdarə paneli, Reklam',
      needs: ['OAuth client ID', 'OAuth client secret', 'Refresh token', 'Publisher ID (pub-…)'],
      steps: [
        'Google Cloud Console → APIs & Services → Library → AdMob API-ni aktivləşdirin.',
        'OAuth consent screen → External → Google hesabınızı test istifadəçisi kimi əlavə edin → scope: https://www.googleapis.com/auth/admob.readonly.',
        'Credentials → OAuth client ID → Web application, redirect URI: https://developers.google.com/oauthplayground.',
        'developers.google.com/oauthplayground → dişli işarəsi → Use your own OAuth credentials → admob.readonly scope → Authorize → Exchange code → refresh token-i kopyalayın.',
        'AdMob → Settings → Account information → Publisher ID.',
      ],
      whereAdd: 'İnteqrasiyalar → AdMob → Qoş',
      note: 'Consent screen "Testing" statusunda olduqca Google refresh token-i 7 gündən sonra etibarsız edir. İşləməyə davam etməsi üçün onu "In production" statusuna keçirin.',
    },
    {
      id: 'revenuecat',
      name: 'RevenueCat',
      feeds: 'İdarə paneli, Abunələr (MRR, aktiv abunələr)',
      needs: ['Secret API key v2 (sk_…, yalnız oxuma)', 'Project ID (proj…)'],
      steps: ['RevenueCat → Project settings → API keys → yalnız oxuma icazəli yeni v2 secret key.', 'Project ID layihə ayarlarında göstərilir.'],
      whereAdd: 'İnteqrasiyalar → RevenueCat → Qoş',
      note: 'Həm mağazanın, həm də RevenueCat-in göndərdiyi eyni əməliyyat bir dəfə sayılır.',
      docsUrl: 'https://www.revenuecat.com/docs/api-v2',
    },
    {
      id: 'stripe',
      name: 'Stripe',
      feeds: 'İdarə paneli, Gəlir, Abunələr (veb / desktop)',
      needs: ['Restricted API key (rk_live_… və ya rk_test_…)'],
      steps: ['Stripe Dashboard → Developers → API keys → Create restricted key.', 'Balance, Charges, Subscriptions və Prices üçün yalnız Read icazəsi verin. Başqa heç nə.'],
      whereAdd: 'İnteqrasiyalar → Stripe → Qoş',
      note: 'Tam secret key (sk_…) qəsdən qəbul olunmur: DevPulse-a yalnız oxumaq lazımdır.',
      docsUrl: 'https://docs.stripe.com/keys#create-restricted-api-secret-key',
    },
    {
      id: 'paddle',
      name: 'Paddle',
      feeds: 'İdarə paneli, Gəlir, Abunələr (veb satışlar)',
      needs: ['API açarı'],
      steps: [
        'Paddle → Developer tools → Authentication → New API key: transactions, adjustments, subscriptions və products üçün oxuma icazəsi ilə.',
      ],
      whereAdd: 'İnteqrasiyalar → Paddle → Qoş',
    },
    {
      id: 'lemon_squeezy',
      name: 'Lemon Squeezy',
      feeds: 'İdarə paneli, Gəlir, Abunələr (veb satışlar)',
      needs: ['API açarı', 'Mağaza ID (istəyə görə)'],
      steps: [
        'Lemon Squeezy → Settings → API, canlı (live) rejimdə yaradılmış.',
      ],
      whereAdd: 'İnteqrasiyalar → Lemon Squeezy → Qoş',
      note: 'Lemon Squeezy öz haqqını bildirmir, ona görə açıq tariflə hesablanır: hər satışdan 5% + 50¢.',
    },
    {
      id: 'apple_ads',
      name: 'Apple Ads',
      feeds: 'İdarə paneli, Reklam xərci',
      needs: ['Client ID', 'Team ID', 'Key ID', 'Reklam hesabı ID (org ID)', 'Gizli açar (.pem)'],
      steps: [
        'ads.apple.com → Account settings → User management: “API Account Read Only” rolu ilə istifadəçi dəvət edin, sonra onunla daxil olun.',
        'Kompüterinizdə gizli açar yaradın: openssl ecparam -genkey -name prime256v1 -noout -out private-key.pem',
        'Açıq açarı yaradın: openssl ec -in private-key.pem -pubout -out public-key.pem. Onu Account settings → API bölməsinə yapışdırıb yadda saxlayın.',
        'Orada göstərilən client ID, team ID və key ID-ni kopyalayın, private-key.pem faylını isə aşağıya yapışdırın.',
      ],
      whereAdd: 'İnteqrasiyalar → Apple Ads → Qoş',
    },
    {
      id: 'google_ads',
      name: 'Google Ads',
      feeds: 'İdarə paneli, Reklam xərci',
      needs: ['Google ilə giriş və ya OAuth client və refresh token', 'Developer token', 'Müştəri ID (istəyə görə)'],
      steps: [
        'Google Ads menecer hesabı → Admin → API Center: developer token-i kopyalayın. Real hesabları oxumaq üçün Google onu “Basic access” səviyyəsində təsdiqləməlidir.',
        'console.cloud.google.com: “Google Ads API”-ni aktivləşdirin və https://developers.google.com/oauthplayground yönləndirmə ünvanı ilə OAuth client ID (Web application) yaradın.',
        'developers.google.com/oauthplayground → dişli işarəsi → öz məlumatlarınız → scope https://www.googleapis.com/auth/adwords → Authorize → refresh token-i kopyalayın.',
      ],
      whereAdd: 'İnteqrasiyalar → Google Ads → Qoş',
      note: 'Serverin öz Google client-i və developer token-i varsa, “Google ilə daxil ol” kifayətdir.',
    },
    {
      id: 'meta_ads',
      name: 'Meta Ads (Facebook, Instagram)',
      feeds: 'İdarə paneli, Reklam xərci',
      needs: ['Reklam hesabı ID', 'ads_read icazəli sistem istifadəçisi tokeni'],
      steps: [
        'developers.facebook.com → Business tipli tətbiq yaradın və “Marketing API” əlavə edin.',
        'business.facebook.com → Settings → System users: istifadəçi əlavə edin və reklam hesabınızı ona təyin edin.',
        'Generate token → tətbiqi seçin → ads_read icazəsi → müddət: Never → kopyalayın.',
      ],
      whereAdd: 'İnteqrasiyalar → Meta Ads → Qoş',
    },
    {
      id: 'applovin_max',
      name: 'AppLovin MAX',
      feeds: 'İdarə paneli, Reklam',
      needs: ['Report Key'],
      steps: [
        'AppLovin paneli → Account → General → Keys → Report Key.',
      ],
      whereAdd: 'İnteqrasiyalar → AppLovin MAX → Qoş',
      note: 'AppLovin MAX və LevelPlay vasitəçilik etdiyi bütün şəbəkələri bildirir. AdMob qoşulu olanda onun payı buradan çıxılır, çünki eyni pulu AdMob özü bildirir.',
    },
    {
      id: 'levelplay',
      name: 'Unity LevelPlay',
      feeds: 'İdarə paneli, Reklam',
      needs: ['Secret key', 'Refresh token'],
      steps: [
        'LevelPlay → My account → API credentials.',
      ],
      whereAdd: 'İnteqrasiyalar → Unity LevelPlay → Qoş',
    },
  ],

  sdk: {
    steps: [
      'Tətbiqlər → tətbiqiniz → SDK: ingest açarını (dpk_…) kopyalayın. Açar yalnız həmin tətbiqə məlumat əlavə edir. Sızsa, "Yeni açar" düyməsini basın.',
      'JavaScript / React Native / veb: repodakı sdk/js/devpulse.ts faylını tətbiqinizə kopyalayın. Digər platformalar: X-DevPulse-Key başlığı ilə adi HTTPS POST (Kotlin, Swift və Flutter nümunələri docs/SDK.md faylındadır).',
      'Girişdə identify(), açılışda track("session_start"), lazım olan yerlərdə isə crash / log / feedback çağırın.',
      'İlk məlumat gələn kimi SDK kartında istifadəçi sayı və son məlumatın vaxtı görünür. Məlumat bütün planlarda toplanır, onu göstərən səhifələr isə Pro-dadır.',
    ],
    code: SDK_CODE,
  },

  env: [
    { name: 'DATABASE_URL', purpose: 'Verilənlər bazası. Standart olaraq SQLite, istehsal üçün PostgreSQL.', example: 'postgresql+psycopg://user:pass@host:5432/devpulse' },
    { name: 'DEVPULSE_SECRET_KEY', purpose: 'Saxlanılan provayder açarlarını şifrələyir. Real hesabları qoşmazdan əvvəl təyin edin və ehtiyat nüsxəsini saxlayın.' },
    { name: 'COOKIE_SECURE', purpose: 'HTTPS ilə işləyəndə true.', example: 'true' },
    { name: 'ALLOW_REGISTRATION', purpose: 'Öz hesabınızı yaratdıqdan sonra false edin ki, başqası qeydiyyatdan keçə bilməsin.', example: 'false' },
    { name: 'SEED_DEMO_DATA', purpose: 'Yeni iş sahələrini işarələnmiş demo məlumatlarla doldurur.', example: 'true' },
    { name: 'SYNC_INTERVAL_HOURS', purpose: 'Qoşulmuş inteqrasiyaların nə qədər tez-tez sinxronlaşdığı.', example: '24' },
    { name: 'SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM', purpose: 'E-poçt xəbərdarlıqları və həftəlik xülasə (istəyə görə).' },
    { name: 'PUBLIC_URL', purpose: 'Serverin açıq ünvanı. SMTP ilə birlikdə şifrə bərpası və e-poçt təsdiqi keçidlərini işə salır.', example: 'https://devpulse.example.com' },
    { name: 'GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET', purpose: 'AdMob və Google Ads üçün “Google ilə daxil ol” (istəyə görə).' },
    { name: 'GOOGLE_ADS_DEVELOPER_TOKEN', purpose: 'Bütün iş sahələri üçün ortaq Google Ads developer token-i. İstifadəçilərə öz tokeni lazım olmur (istəyə görə).' },
    { name: 'TELEGRAM_BOT_TOKEN', purpose: 'Hamı üçün bir Telegram botu, @BotFather-dən. Olmasa, hər istifadəçi öz botunu əlavə edir (istəyə görə).' },
    { name: 'FREE_APP_LIMIT, FREE_HISTORY_DAYS', purpose: 'Pulsuz planın limitləri.', example: '2, 30' },
    { name: 'INSIGHTS_PROVIDER, ANTHROPIC_API_KEY', purpose: 'Daxili qaydaların əvəzinə süni intellekt təhlilləri (istəyə görə, ödənişli API).', example: 'anthropic' },
    { name: 'BILLING_STRIPE_SECRET_KEY, BILLING_STRIPE_PRICE_ID, BILLING_STRIPE_WEBHOOK_SECRET, PUBLIC_URL', purpose: 'Pro planı Stripe Billing ilə satmaq (istəyə görə).' },
    { name: 'DEFAULT_PLAN', purpose: 'pro dəyəri bütün iş sahələri üçün bütün modulları açır (özünüz üçün host edəndə).', example: 'pro' },
    { name: 'SUPERADMIN_EMAILS', purpose: 'Bu DevPulse-u idarə edənlərin e-poçtları. Onlar Admin səhifəsini görür: bütün müştərilər, Pro vermək və götürmək.', example: 'you@example.com' },
    { name: 'VITE_HELP_VIDEO_URL', purpose: 'Frontend (frontend/.env, build zamanı): bu səhifədə video kimi göstərilən YouTube, Vimeo və ya Loom linki.', example: 'https://www.youtube.com/watch?v=…' },
  ],

  faq: [
    {
      q: 'Niyə "Demo məlumatlar" görürəm?',
      a: 'Provayder qoşulana qədər hər iş sahəsi dörd uydurma tətbiq üçün yaradılmış nümunə məlumatları göstərir ki, sistemi araşdıra biləsiniz. Real hesab qoşduqda həmin provayderin demo məlumatları əvəz olunur. Demo məlumatları Ayarlarda silə və ya serverdə SEED_DEMO_DATA=false təyin edə bilərsiniz.',
    },
    {
      q: 'Hansı səhifəyə hansı açar lazımdır?',
      a: 'İdarə paneli, Gəlir və Abunələr: App Store Connect, Google Play, RevenueCat, Stripe, Paddle və ya Lemon Squeezy. Reklam: AdMob, AppLovin MAX və ya LevelPlay. Reklam xərci: Apple Ads, Google Ads və ya Meta Ads. Mağaza rəyləri: App Store Connect və Google Play. İstifadəçilər, Premium, Mənbələr, Rəylər, Çökmələr, Loqlar: tətbiqinizdəki DevPulse SDK. Bildirişlər: SDK + Firebase service account. Təhlillər əlinizdə olan məlumatla işləyir. Hər səhifədəki "?" düyməsi onun dəqiq mənbələrini göstərir.',
    },
    {
      q: 'Açarları haraya yazmalıyam?',
      a: 'Provayder açarları: İnteqrasiyalar → provayderin kartı → Qoş (yalnız iş sahəsinin sahibi). SDK ingest açarı və Firebase JSON: Tətbiqlər → tətbiqiniz → SDK. Server ayarları (SMTP, süni intellekt, ödəniş): backend/.env və ya hostinq paneli. Gizli açarları heç vaxt frontend/.env faylına yazmayın: VITE_* dəyərləri hamıya açıqdır.',
    },
    {
      q: 'Açarlarımı DevPulse-a vermək təhlükəsizdirmi?',
      a: 'Yalnız oxuma açarlarından istifadə edin (Finance/Sales rolu, Stripe restricted key, yalnız oxuma RevenueCat açarı). Açarlar provayderdə yoxlanılır, serverdə DEVPULSE_SECRET_KEY ilə şifrələnir və heç vaxt brauzerə qaytarılmır. Rəqəmlər yalnız özünüzün qoşduğu yerlərə göndərilir: Telegram, Slack və ya Discord hesabatları, e-poçt və süni intellekt təhlilləri.',
    },
    {
      q: 'Google Play 403 / icazə yoxdur xətası verir.',
      a: 'Yeni dəvət olunmuş service account-un hesabat bucket-ini oxuya bilməsi 24–48 saat çəkə bilər. Bundan sonra da alınmırsa, Play Console-dakı hər iki icazəni və bucket ID-nin pubsite_prod_rev_ ilə başladığını yoxlayın. Sonra serverdə yoxlama əmrini işlədin:',
      code: 'docker compose exec devpulse python -m app.cli diagnose google_play_console',
    },
    {
      q: 'AdMob bir həftədən sonra sinxronlaşmağı dayandırdı.',
      a: 'OAuth consent screen hələ "Testing" statusundadır, ona görə Google refresh token-i 7 gündən sonra etibarsız edib. Consent screen-i "In production" statusuna keçirin, yeni refresh token yaradın və yenidən qoşun.',
    },
    {
      q: 'Niyə dünən görünmür və ya bu gün az görünür?',
      a: 'Mağazalar gündəlik hesabatları növbəti gün dərc edir. Google Play qazanc hesabatı isə ayda bir dəfə gəlir (cari ay üçün DevPulse satışlardan 15% komissiya ilə təxmin edir). Sinxronizasiya hər SYNC_INTERVAL_HOURS saatdan bir işləyir (standart 24). Dərhal yeniləmək üçün İnteqrasiyalarda "İndi sinxronlaşdır" düyməsini basın.',
    },
    {
      q: 'Eyni alış həm App Store-da, həm RevenueCat-də görünür. İki dəfə sayılır?',
      a: 'Xeyr. Hər əməliyyatın mağaza tərəfindən verilən ID-si var və o, iş sahəsində unikal olmalıdır. Mağaza hesabatları əvvəl idxal olunur, ona görə RevenueCat-in nüsxəsi ötürülür. İnteqrasiyalar səhifəsi neçə dublikatın ötürüldüyünü göstərir.',
    },
    {
      q: 'İstifadəçilər, Çökmələr və ya Loqlar boşdur.',
      a: 'Bu səhifələri yalnız tətbiqinizdəki SDK doldurur. Açarın düzgün tətbiqə aid olduğunu, endpoint-in /api/ingest/v1 ilə bitdiyini və identify() / track() funksiyalarının həqiqətən çağırıldığını yoxlayın. Məlumat gələn kimi SDK kartında istifadəçi sayı və son məlumatın vaxtı görünür. Bunlar Pro səhifələrdir: pulsuz planda məlumat toplansa da bağlı qalır.',
    },
    {
      q: 'Ingest açarı gizli saxlanılmalıdırmı?',
      a: 'Xeyr. O, yalnız bir tətbiqə məlumat əlavə edə bilir və heç nə oxuya bilmir, ona görə tətbiqin içində saxlamaq təhlükəsizdir. Kimsə ondan sui-istifadə edərsə, "Yeni açar" düyməsini basın: köhnə açar dərhal işləməyi dayandırır.',
    },
    {
      q: 'Pro səhifələri necə açım?',
      a: 'Stripe Billing qurulubsa, Ayarlardan planı yüksəldin. DevPulse-u özünüz üçün host edirsinizsə, serverdə DEFAULT_PLAN=pro təyin edin və ya backend/ qovluğunda bir iş sahəsinin planını dəyişin:',
      code: 'python -m app.cli plan                      # iş sahələri və id-ləri\npython -m app.cli plan pro --workspace 1',
    },
    {
      q: '“Reklam xərcindən sonra” xalis mənfəətimdir?',
      a: 'Xeyr. Bu, xalis gəlirdən reklam xərci çıxılmış məbləğdir. Vergilər, maaşlar, serverlər və digər xərclər daxil deyil. Ümumi ROAS təkcə reklamdan gələn gəliri yox, dövrün bütün gəlirini reklam xərci ilə müqayisə edir.',
    },
    {
      q: 'Pulsuz plana nə daxildir?',
      a: 'Bütün inteqrasiyalar və iki tətbiqin son 30 gün üçün idarə paneli. Digər tətbiqlərinizin və köhnə günlərin məlumatları da toplanır, planı yüksəltdikdə hazır olur.',
    },
    {
      q: 'Gündəlik hesabatı Telegram, Slack və ya Discord-da necə alım?',
      a: 'Ayarlar → Bildirişlər → Telegram, Slack və Discord → Kanal əlavə et. Telegram üçün bot açılır: Start düyməsini basın. Slack və Discord üçün webhook ünvanını yapışdırın. Sonra saatı seçin və nümunə üçün “İndi göndər” düyməsini basın.',
    },
    {
      q: 'E-poçt xəbərdarlıqlarını necə alım?',
      a: 'Serverdə SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD və SMTP_FROM təyin edin (istənilən SMTP provayderi olar), API-ni yenidən başladın, sonra Ayarlar → Bildirişlər bölməsində xəbərdarlıqları seçin.',
    },
    {
      q: '"DevPulse backend-i işləmir" yazılır',
      a: 'Veb tətbiqə API lazımdır. Onu ayrıca terminalda başladın və ya hər ikisini başladan ./start.sh (Windows-da start.bat) faylını işə salın:',
      code: 'cd backend\nsource .venv/bin/activate\nuvicorn app.main:app --reload --port 8000',
    },
    {
      q: 'Rəqəmlər necə hesablanır?',
      a: 'Xalis = ümumi − geri qaytarmalar − komissiyalar. Reklam gəliri artıq Google-un payı çıxılmış şəkildə gəlir. Churn = ləğvetmələr ÷ dövrün əvvəlindəki aktiv abunələr, 30 günə miqyaslanmış. Hər dövr ondan dərhal əvvəlki eyni uzunluqlu dövrlə müqayisə olunur. Tam təriflər: docs/ANALYTICS.md.',
    },
    {
      q: 'Bu səhifəyə necə video əlavə edim?',
      a: 'Ekran videosu çəkin, YouTube-a (siyahıda olmayan kimi də olar), Vimeo-ya və ya Loom-a yükləyin, linki frontend/.env faylına yazın və frontend-i yenidən build edin:',
      code: 'VITE_HELP_VIDEO_URL=https://www.youtube.com/watch?v=…',
    },
  ],
}

export default az
