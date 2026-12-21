import type { Metadata } from 'next';
import { JetBrains_Mono, Schibsted_Grotesk } from 'next/font/google';
import Link from 'next/link';
import type { ReactNode } from 'react';
import './globals.css';

const text = Schibsted_Grotesk({ subsets: ['latin'], variable: '--font-text' });
const code = JetBrains_Mono({ subsets: ['latin'], variable: '--font-code' });

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? 'http://localhost:3100'),
  title: { default: 'Witness: bug reports become failing tests', template: '%s | Witness' },
  description:
    'Assign a Jira bug to Witness. It writes a test that fails because of the bug, finds the commit that broke it, and opens a Bitbucket pull request with the fix.',
};

function Mark() {
  return (
    <svg viewBox="0 0 36 28" className="h-6" aria-hidden>
      <g fill="var(--idle)">
        <rect x="0" y="9" width="4" height="10" rx="1" />
        <rect x="8" y="9" width="4" height="10" rx="1" />
        <rect x="24" y="9" width="4" height="10" rx="1" />
        <rect x="32" y="9" width="4" height="10" rx="1" />
      </g>
      <rect x="16" width="4" height="28" rx="1" fill="var(--fail)" />
    </svg>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${text.variable} ${code.variable}`}>
      <body className="mx-auto flex min-h-dvh max-w-6xl flex-col px-5 sm:px-8">
        <header className="flex items-center justify-between py-6">
          <Link href="/" className="flex items-center gap-3 text-xl font-semibold tracking-tight">
            <Mark />
            Witness
          </Link>
          <nav>
            <Link href="/install" className="text-link underline-offset-4 hover:underline">
              Set up
            </Link>
          </nav>
        </header>
        <main className="flex-1">{children}</main>
        <footer className="mt-24 flex gap-6 border-t border-rule py-8 text-muted">
          <Link href="/privacy" className="hover:text-ink">
            Privacy
          </Link>
          <Link href="/terms" className="hover:text-ink">
            Terms
          </Link>
          <Link href="/support" className="hover:text-ink">
            Support
          </Link>
          <Link href="/install" className="hover:text-ink">
            Set up
          </Link>
        </footer>
      </body>
    </html>
  );
}
