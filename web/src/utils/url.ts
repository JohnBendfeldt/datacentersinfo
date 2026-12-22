function hasControlChar(value: string): boolean {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code <= 0x1f || code === 0x7f) return true;
  }
  return false;
}

/**
 * Validate external URLs before rendering them in `<a href>` or submitting to APIs.
 * Strictly allows only `http:` and `https:` protocols without credentials, whitespace, or control chars.
 */
export function safeExternalUrl(raw?: string | null): string | null {
  if (!raw || hasControlChar(raw)) return null;
  const trimmed = raw.trim();
  if (!trimmed || /\s/.test(trimmed)) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    const authority = trimmed.slice(parsed.protocol.length + 2).split(/[/?#]/, 1)[0];
    if (parsed.username || parsed.password || authority.includes('@')) {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}
