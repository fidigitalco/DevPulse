/** Text of the super admin page. English is the source; other languages without a copy read English. */
export interface AdminText {
  title: string;
  desc: string;
  kpi: {
    customers: string;
    new7: string;
    new30: string;
    active7: string;
    pro: string;
    live: string;
    apps: string;
    sdkUsers: string;
  };
  defaultPlanPro: string;
  signups: string;
  signupsDesc: string;
  customers: string;
  search: string;
  planAll: string;
  col: {
    workspace: string;
    owner: string;
    plan: string;
    usage: string;
    lastActive: string;
    created: string;
    actions: string;
  };
  never: string;
  appsN: string;
  sdkN: string;
  membersN: string;
  noLive: string;
  until: string;
  stripe: string;
  disabled: string;
  makePro: string;
  makeFree: string;
  disable: string;
  enable: string;
  planTitle: string;
  planBody: string;
  planUntil: string;
  month1: string;
  monthsN: string;
  planUntilHint: string;
  save: string;
  cancel: string;
  saved: string;
  disableTitle: string;
  disableBody: string;
  enabled: string;
  disabledToast: string;
  empty: string;
  forbidden: string;
}

const en: AdminText = {
  title: "Super admin",
  desc: "Every customer of this DevPulse installation",
  kpi: {
    customers: "Customers",
    new7: "New, 7 days",
    new30: "New, 30 days",
    active7: "Active, 7 days",
    pro: "Pro workspaces",
    live: "With a live integration",
    apps: "Customer apps",
    sdkUsers: "SDK users tracked",
  },
  defaultPlanPro:
    "DEFAULT_PLAN=pro is set on the server, so every workspace is Pro regardless of its own plan.",
  signups: "Sign-ups",
  signupsDesc: "New accounts per day, last 30 days",
  customers: "Customers",
  search: "Search by workspace, name or e-mail",
  planAll: "All plans",
  col: {
    workspace: "Workspace",
    owner: "Owner",
    plan: "Plan",
    usage: "Usage",
    lastActive: "Last active",
    created: "Signed up",
    actions: "Actions",
  },
  never: "Never",
  appsN: "{n} apps",
  sdkN: "{n} SDK users",
  membersN: "{n} members",
  noLive: "No live integration",
  until: "until {date}",
  stripe: "Stripe",
  disabled: "Disabled",
  makePro: "Give Pro",
  makeFree: "Set to Free",
  disable: "Disable",
  enable: "Enable",
  planTitle: "Give Pro to {name}",
  planBody:
    "Unlocks Users, Premium, Sources, Push, Feedback, Crashes and Logs for this workspace.",
  planUntil: "Last paid day",
  month1: "1 month",
  monthsN: "{n} months",
  planUntilHint: "Leave empty for Pro without an end date.",
  save: "Save",
  cancel: "Cancel",
  saved: "Plan updated",
  disableTitle: "Disable {email}?",
  disableBody:
    "They are signed out everywhere at once and cannot sign in until you enable the account again. Their data is kept.",
  enabled: "Account enabled",
  disabledToast: "Account disabled",
  empty: "No customer matches.",
  forbidden:
    "Only the e-mail addresses in SUPERADMIN_EMAILS on the server can open this page.",
};

const az: AdminText = {
  title: "Super admin",
  desc: "Bu DevPulse quraşdırmasının bütün müştəriləri",
  kpi: {
    customers: "Müştərilər",
    new7: "Yeni, 7 gün",
    new30: "Yeni, 30 gün",
    active7: "Aktiv, 7 gün",
    pro: "Pro iş sahələri",
    live: "Real inteqrasiyası olan",
    apps: "Müştəri tətbiqləri",
    sdkUsers: "SDK istifadəçiləri",
  },
  defaultPlanPro:
    "Serverdə DEFAULT_PLAN=pro təyin olunub: öz planından asılı olmayaraq bütün iş sahələri Pro-dur.",
  signups: "Qeydiyyatlar",
  signupsDesc: "Gündəlik yeni hesablar, son 30 gün",
  customers: "Müştərilər",
  search: "İş sahəsi, ad və ya e-poçt üzrə axtar",
  planAll: "Bütün planlar",
  col: {
    workspace: "İş sahəsi",
    owner: "Sahibi",
    plan: "Plan",
    usage: "İstifadə",
    lastActive: "Son aktivlik",
    created: "Qeydiyyat",
    actions: "Əməliyyatlar",
  },
  never: "Heç vaxt",
  appsN: "{n} tətbiq",
  sdkN: "{n} SDK istifadəçisi",
  membersN: "{n} üzv",
  noLive: "Real inteqrasiya yoxdur",
  until: "{date} tarixinədək",
  stripe: "Stripe",
  disabled: "Bloklanıb",
  makePro: "Pro ver",
  makeFree: "Pulsuza keçir",
  disable: "Blokla",
  enable: "Blokdan çıxar",
  planTitle: "{name} üçün Pro",
  planBody:
    "Bu iş sahəsi üçün İstifadəçilər, Premium, Mənbələr, Push, Rəylər, Çökmələr və Loqlar açılır.",
  planUntil: "Son ödənişli gün",
  month1: "1 ay",
  monthsN: "{n} ay",
  planUntilHint: "Müddətsiz Pro üçün boş saxla.",
  save: "Yadda saxla",
  cancel: "Ləğv et",
  saved: "Plan yeniləndi",
  disableTitle: "{email} bloklansın?",
  disableBody:
    "Bütün cihazlardan dərhal çıxış edilir və hesabı yenidən açana qədər daxil ola bilmir. Məlumatları silinmir.",
  enabled: "Hesab blokdan çıxarıldı",
  disabledToast: "Hesab bloklandı",
  empty: "Uyğun müştəri tapılmadı.",
  forbidden:
    "Bu səhifəni yalnız serverdəki SUPERADMIN_EMAILS siyahısında olan e-poçtlar aça bilər.",
};

const BY_LANG: Record<string, AdminText> = { en, az };

export function adminText(code: string): AdminText {
  return BY_LANG[code] ?? en;
}
