/**
 * Validate external URLs before rendering them in `<a href>` or submitting to APIs.
 * Strictly allows only `http:` and `https:` protocols to prevent `javascript:` / `data:` XSS.
 */
export function safeExternalUrl(raw?: string | null): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}
