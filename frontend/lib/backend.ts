export const sessionCookie = 'docmind_session';

export function backend(path: string) {
  const base = process.env.BACKEND_URL || 'http://127.0.0.1:8000';
  return new URL('/api/' + path, base);
}
