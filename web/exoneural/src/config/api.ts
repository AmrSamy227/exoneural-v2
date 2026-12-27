/**
 * Centralized API configuration for ExoNeural frontend.
 * Uses VITE_API_BASE_URL in production (Vercel -> Render).
 */

const rawEnvBaseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
  (import.meta.env.VITE_API_URL as string | undefined) ||
  '';

const trimmedEnvBaseUrl = rawEnvBaseUrl.trim().replace(/\/+$/, '');

function resolveApiBaseUrl(): string {
  if (trimmedEnvBaseUrl) {
    return trimmedEnvBaseUrl;
  }
  if (import.meta.env.DEV) {
    const host =
      typeof window !== 'undefined' && window.location.hostname
        ? window.location.hostname
        : 'localhost';
    return `http://${host}:5000`;
  }
  if (typeof console !== 'undefined') {
    console.error(
      '[ExoNeural] VITE_API_BASE_URL is not configured for production build.'
    );
  }
  return '';
}

export const API_BASE_URL = resolveApiBaseUrl();
export const isApiConfigured = API_BASE_URL.length > 0;
export const API_TIMEOUT = Number(import.meta.env.VITE_API_TIMEOUT) || 30000;

export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}
