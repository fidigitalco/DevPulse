import type { LandingContent } from './content'

const tr: LandingContent = {
  nav: { features: 'Özellikler', how: 'Nasıl çalışır', pricing: 'Fiyatlar', faq: 'SSS', guide: 'Geliştiriciler için', signIn: 'Giriş yap', start: 'Başla', dashboard: 'Panoyu aç' },
  hero: {
    eyebrow: 'Bağımsız geliştiriciler ve küçük stüdyolar için',
    title: 'Uygulamalarınızın tüm geliri',
    titleAccent: 'tek panoda.',
    body: 'Mağazalarınız, abonelikleriniz, reklam geliriniz ve reklam harcamanız tek yerde. Her sabah on konsol açmadan ne kazandığınızı, reklamların kaça mal olduğunu ve geriye ne kaldığını görün.',
    primary: 'Ücretsiz başla',
    secondary: 'Giriş yap',
    note: 'Demo verilerle açılır; hiçbir şey bağlamadan inceleyebilirsiniz.',
    plan: 'Ücretsiz: 2 uygulama ve son 30 gün. Pro: tüm uygulamalar, tüm geçmiş ve canlı bildirimler.',
  },
  preview: { gross: 'Brüt gelir', net: 'Net gelir', mrr: 'MRR', ads: 'Reklam geliri', chart: 'Gelir, son 30 gün', sources: 'Kaynağa göre', demo: 'Demo veri' },
  sourcesTitle: 'Zaten kullandığınız platformlardan okur',
  features: {
    title: 'Bir uygulama işinin takip etmesi gereken her şey',
    desc: 'Mağazalardan gelen para ve mağazaların kullanıcılarınız hakkında söylemedikleri.',
    items: [
      { title: 'Gelir, her şey düşüldükten sonra', body: 'Uygulama, mağaza ve gün bazında brüt gelir, iadeler, komisyonlar ve net gelir. İki sağlayıcı bildirse bile her işlem bir kez sayılır.' },
      { title: 'Abonelikler', body: 'iOS, Android ve web genelinde MRR, ARR, aktif, yeni ve iptal edilen abonelikler, 30 günlük kayıp oranı ve ARPU.' },
      { title: 'Reklamlardan sonra kalan', body: 'Apple Ads, Google Ads ve Meta Ads harcaması gerçek mağaza gelirinin yanında: her uygulama ve kampanya için ROAS, yükleme başına maliyet ve kalan tutar.' },
      { title: 'Reklam geliri', body: 'AdMob, AppLovin MAX ve Unity LevelPlay kazancı, gösterimler ve eCPM. İkisinin bildirdiği aynı para bir kez sayılır.' },
      { title: 'Mağaza yorumları', body: 'App Store ve Google Play yorumları tek listede. Puana göre filtreleyin, yanıtsızları bulun ve DevPulse içinden yanıtlayın.' },
      { title: 'Telegram, Slack veya Discord’da rapor', body: 'Her sabah dünün özeti tek mesajda; gelir sert değiştiğinde veya senkronizasyon başarısız olduğunda uyarı.' },
      { title: 'Sade dille içgörüler', body: 'DevPulse neyin değiştiğini sade dille söyler: “İptaller %18 arttı”, “1.000 gösterim başına reklam geliri düşüyor”. Her dönem öncekiyle karşılaştırılır.' },
      { title: 'Yalnızca satışlar değil, kullanıcılar da', body: 'Küçük bir SDK uygulamalarınızı kimin kullandığını, nereden geldiğini, kimin ödediğini ve kimin denemede olduğunu gösterir.' },
      { title: 'Çökmeler, günlükler, geri bildirim, push', body: 'Gruplanmış çökmeler, aranabilir günlükler, uygulama içi geri bildirim ve istediğiniz gruba push bildirimleri, hepsi aynı yerde.' },
    ],
  },
  how: {
    title: 'Dakikalar içinde hazır',
    desc: 'Gelir için kod gerekmez. SDK isteğe bağlıdır.',
    steps: [
      { title: 'Hesap oluşturun', body: 'Çalışma alanınız dört örnek uygulamanın demo verisiyle açılır; her sayfada bakacak bir şey olur.' },
      { title: 'Salt okunur anahtarları bağlayın', body: 'Mağaza, ödeme ve reklam hesaplarınızın anahtarlarını yapıştırın; her adım açıklanır. İlk senkronizasyon son 90 günü yükler.' },
      { title: 'Daha fazlası için SDK ekleyin', body: 'Tek bir dosyayı kopyalayın veya düz bir HTTPS adresini çağırın: kullanıcılar, kaynaklar, çökmeler, günlükler ve geri bildirim açılır.' },
    ],
  },
  trust: {
    title: 'Anahtarlarınız ve verileriniz sizin kalır',
    body: 'DevPulse’u burada kullanın veya kendi sunucunuzda tek bir Docker konteyneri olarak çalıştırın.',
    points: [
      'Salt okunur anahtarlar yeterlidir; tam Stripe gizli anahtarları bilerek reddedilir.',
      'Anahtarlar doğrulanır, şifreli saklanır ve tarayıcıya asla geri gönderilmez.',
      'Herhangi bir Docker sunucusunda, Coolify veya Dokploy’da çalışır; SQLite veya PostgreSQL.',
      'Hesabınızı ve tüm verilerini istediğiniz an kendiniz silebilirsiniz.',
    ],
  },
  pricing: {
    title: 'Sade planlar',
    desc: 'İki uygulamayla ücretsiz başlayın. Pro, kaç uygulamanız olursa olsun her şeyi açar.',
    free: { name: 'Ücretsiz', tagline: 'İlk uygulamalarınız için', items: ['2 uygulamanın panosu', 'Son 30 gün', '12 entegrasyonun tamamı', 'SDK verileri ilk günden toplanır'], cta: 'Ücretsiz başla' },
    pro: {
      name: 'Pro',
      tagline: 'Para ve arkasındaki insanlar',
      items: ['Sınırsız uygulama ve tüm geçmiş', 'Reklam harcaması, ROAS ve reklamlardan sonra kalan', 'Gelir, Abonelikler, Reklam', 'Mağaza yorumları ve yanıtlar', 'Telegram, Slack ve Discord raporları', 'İçgörüler, e-posta uyarıları ve haftalık özet', 'Kullanıcılar, Premium kullanıcılar, Kaynaklar', 'Çökmeler, Günlükler, Geri bildirim', 'Push bildirimleri', 'Sesli canlı bildirimler: yeni kullanıcı, ödeme, silinen hesap'],
      cta: 'Demo verilerle dene',
      badge: 'En popüler',
    },
    selfHost: 'Kendiniz için mi barındırıyorsunuz? DEFAULT_PLAN=pro ayarlayın, tüm modüller açılır.',
  },
  faq: {
    title: 'Sorular',
    items: [
      { q: 'Kod yazmam gerekiyor mu?', a: 'Gelir, abonelik ve reklamlar için hayır: bunlar salt okunur anahtarlardan gelir. Yalnızca kullanıcı, çökme, günlük ve geri bildirim sayfaları için uygulamanızda SDK gerekir.' },
      { q: 'Hangi platformlar destekleniyor?', a: 'App Store Connect, Google Play Console ve RevenueCat; Stripe, Paddle ve Lemon Squeezy; AdMob, AppLovin MAX ve Unity LevelPlay; Apple Ads, Google Ads ve Meta Ads. Diğer reklam kanalları elle veya CSV dosyasından eklenebilir. SDK; JavaScript, React Native, Kotlin, Swift, Flutter, Unity veya herhangi bir backend ile çalışır.' },
      { q: '“Reklam harcamasından sonra” kârım mı?', a: 'Hayır. Net gelirden reklam maliyetinin çıkarılmış hâlidir. Vergiler, maaşlar, sunucular ve diğer giderler dahil değildir.' },
      { q: 'Verilerim güvende mi?', a: 'Anahtarlar şifrelenir, tarayıcıya geri gönderilmez ve salt okunur erişim yeterlidir. İsterseniz DevPulse’u kendi sunucunuzda çalıştırabilirsiniz.' },
      { q: 'Hiçbir şey bağlamadan deneyebilir miyim?', a: 'Evet. Her yeni çalışma alanı açıkça işaretlenmiş demo verilerle başlar ve rehberli tur her şeyin yerini gösterir.' },
    ],
  },
  final: { title: 'Her sabah on konsol açmaya son.', body: 'Bir çalışma alanı oluşturun ve bir dakikadan kısa sürede demo verilerle keşfedin.', cta: 'Çalışma alanı oluştur' },
  footer: { tagline: 'Bağımsız geliştiriciler için gelir ve analitik', language: 'Dil' },
}

export default tr
