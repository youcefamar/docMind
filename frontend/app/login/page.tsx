'use client';

import React, { useState } from 'react';

import { BrainCircuit, Lock, User, ArrowRight, ShieldCheck } from 'lucide-react';

export default function LoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');


  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');

    try {
      const response = await fetch('/api/backend/session', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      if (response.ok) {
        window.localStorage.removeItem('docmind.chat-session.v1');
        window.sessionStorage.removeItem('docmind.chat-session.v1');
        window.localStorage.setItem('docmind.session-change', crypto.randomUUID());
        window.location.replace('/');
        return;
      }
      setError(response.status === 401 ? 'Invalid username or password.' : 'Sign-in unavailable. Check the local API.');
    } catch {
      setError('Could not reach the local server.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-[80vh] items-center justify-center p-4">
      <div className="w-full max-w-md space-y-6 rounded-3xl border border-[#e8e8e5] bg-white p-8 shadow-[0_20px_60px_rgba(32,33,36,0.07)]">
        
        {/* Brand */}
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-900 text-white shadow-sm">
            <BrainCircuit className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Welcome to DocMind</h1>
          <p className="text-xs text-slate-500">Sign in to access your private knowledge workspace</p>
        </div>

        {/* Login Form */}
        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label
              htmlFor="username"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Username
            </label>
            <div className="relative">
              <User className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-xl border border-[#e2e2df] bg-[#fafaf9] py-2.5 pl-10 pr-4 text-sm text-slate-800 transition-colors focus:border-slate-400 focus:bg-white focus:outline-none"
                required
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="password"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Password
            </label>
            <div className="relative">
              <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[#e2e2df] bg-[#fafaf9] py-2.5 pl-10 pr-4 text-sm text-slate-800 transition-colors focus:border-slate-400 focus:bg-white focus:outline-none"
                required
              />
            </div>
          </div>

          {error && (
            <p className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 py-3 text-sm font-medium text-white shadow-sm transition-all hover:bg-slate-700"
          >
            <span>{isLoading ? 'Signing in...' : 'Sign In to Workspace'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>

        <div className="border-t border-[#eeeeeb] pt-4 text-center">
          <p className="flex items-center justify-center gap-1 text-[11px] text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
            Use the local account issued by your administrator.
          </p>
        </div>

      </div>
    </div>
  );
}
