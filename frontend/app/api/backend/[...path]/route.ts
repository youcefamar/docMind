import { NextRequest, NextResponse } from 'next/server';
import { backend, sessionCookie } from '@/lib/backend';

type Context = { params: Promise<{ path: string[] }> };
const allowed = /^(session|search|ask|upload|docs|config|runtime\/status|sources\/(sync|status)|doc\/[a-zA-Z0-9_-]+(\/(reindex|preview|download))?|models(\/[a-zA-Z0-9_-]+)?)$/;

async function forward(request: NextRequest, context: Context) {
  const path = (await context.params).path.join('/');
  if (!allowed.test(path)) return new NextResponse(null, { status: 404 });
  const method = request.method;
  if (method !== 'GET') {
    const origin = request.headers.get('origin');
    if (!origin || !URL.canParse(origin) || new URL(origin).host !== request.headers.get('host')) {
      return NextResponse.json({ detail: 'Same-origin request required.' }, { status: 403 });
    }
  }
  const login = path === 'session' && method === 'POST';
  const logout = path === 'session' && method === 'DELETE';
  const token = request.cookies.get(sessionCookie)?.value;
  if (!token && !login && !logout) {
    return NextResponse.json({ detail: 'Sign in required.' }, { status: 401 });
  }
  const headers = new Headers();
  const contentType = request.headers.get('content-type');
  if (contentType) headers.set('content-type', contentType);
  if (token && !login) headers.set('authorization', 'Bearer ' + token);
  const options: RequestInit & { duplex: 'half' } = {
    method, headers, cache: 'no-store', redirect: 'error', duplex: 'half',
    body: request.body, signal: request.signal,
  };
  try {
    const url = backend(['config', 'models'].includes(path) ? path + '/' : path);
    if (path.endsWith('/preview')) url.search = request.nextUrl.search;
    const upstream = await fetch(url, options);
    const responseHeaders = { 'Cache-Control': 'private, no-store', 'Content-Type': 'application/json' };
    if (path.endsWith('/download') && upstream.ok) {
      return new NextResponse(upstream.body, { headers: {
        ...responseHeaders,
        'Content-Type': 'application/octet-stream',
        'Content-Disposition': upstream.headers.get('content-disposition') || 'attachment',
        'X-Content-Type-Options': 'nosniff',
      }});
    }
    if (login && upstream.ok) {
      const session = await upstream.json();
      const response = NextResponse.json({ authenticated: true }, { headers: responseHeaders });
      response.cookies.set(sessionCookie, session.access_token, {
        httpOnly: true, sameSite: 'strict', path: '/', maxAge: session.expires_in,
        secure: request.nextUrl.protocol === 'https:' || process.env.DOCMIND_SECURE_COOKIE === 'true',
      });
      return response;
    }
    const response = new NextResponse(upstream.body, { status: upstream.status, headers: responseHeaders });
    if (logout || (!login && upstream.status === 401)) response.cookies.delete(sessionCookie);
    return response;
  } catch {
    return NextResponse.json({ detail: 'Local API unavailable.' }, { status: 503 });
  }
}

export { forward as GET, forward as POST, forward as DELETE };
