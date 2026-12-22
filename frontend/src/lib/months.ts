export { toIsoDate } from "./format";

/** Month counts offered as quick choices (date filter, Pro duration). */
export const MONTH_PRESETS = [1, 3, 6, 9, 12] as const;

/** The same day n months later (negative: earlier), clamped to the end of shorter months. */
export function addMonths(d: Date, n: number): Date {
  const target = new Date(d.getFullYear(), d.getMonth() + n, 1);
  const lastDay = new Date(
    target.getFullYear(),
    target.getMonth() + 1,
    0,
  ).getDate();
  return new Date(
    target.getFullYear(),
    target.getMonth(),
    Math.min(d.getDate(), lastDay),
  );
}
