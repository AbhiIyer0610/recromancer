/**
 * The date part (YYYY-MM-DD) of a validated UTC timestamp. No Date, Intl or locale code runs,
 * so the output never depends on the viewer's time zone.
 */
export function formatDate(timestamp: string): string {
  return timestamp.slice(0, 10);
}
