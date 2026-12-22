/** Lower-cases and strips accents, so "ayarlar" finds "Ayarlar" and "sual" finds "Suallar". */
export function normalizeSearch(s: string): string {
  return s
    .toLocaleLowerCase()
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .replace(/ı/g, 'i')
    .replace(/ə/g, 'e')
    .trim()
}
