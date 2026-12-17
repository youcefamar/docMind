import { NextRequest, NextResponse } from 'next/server';
import { backend, sessionCookie } from '@/lib/backend';

export async function proxy(request: NextRequest) {
  const token = request.cookies.get(sessionCookie)?.value;
  function redirect(path: '/login' | '/chat') {
    const target = new URL(path, request.url);
    // The standalone server can see its container port instead of the published port.
    const host = request.headers.get('host');
    if (host && /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i.test(host)) {
      target.host = host;
      if (!/:\d+$/.test(host)) target.port = '';
    }
    return NextResponse.redirect(target, 303);
  }
  if (!token) return redirect('/login');
  try {
    const response = await fetch(backend('session'), {
      headers: { Authorization: 'Bearer ' + token }, cache: 'no-store', redirect: 'error',
    });
    if (!response.ok) return redirect('/login');
    const user = await response.json();
    if (!user.admin && !['/chat', '/search'].includes(request.nextUrl.pathname)) {
      return redirect('/chat');
    }
    const headers = new Headers(request.headers);
    headers.set('x-docmind-user', user.username);
    headers.set('x-docmind-role', user.admin ? 'admin' : 'reader');
    return NextResponse.next({ request: { headers } });
  } catch {
    return redirect('/login');
  }
}

export const config = { matcher: ['/', '/chat', '/search', '/admin'] };
