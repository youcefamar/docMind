import React from 'react';
import { headers } from 'next/headers';
import './globals.css';
import Navbar from '@/components/Navbar';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'DocMind — Internal Knowledge Assistant',
  description: 'Local answers with exact source citations from internal company documents.',
};

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const request = await headers();
  const username = request.get('x-docmind-user');
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#f7f9fa] font-sans text-[#171a1d] antialiased selection:bg-slate-900 selection:text-white">
        {username && <Navbar username={username} admin={request.get('x-docmind-role') === 'admin'} />}
        <main className={username ? 'min-h-screen pt-16 lg:ml-[220px] lg:pt-0' : 'min-h-screen'}>{children}</main>
      </body>
    </html>
  );
}
