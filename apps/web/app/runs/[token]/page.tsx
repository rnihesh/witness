import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { RunView } from '@/components/run-view';
import type { Run } from '@/lib/run';

const api = process.env.WITNESS_API_URL ?? 'http://localhost:8080';

// The address is the only key to a run, so keep it out of search engines and referrer headers.
export const metadata: Metadata = { title: 'Run', robots: { index: false }, referrer: 'no-referrer' };

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const res = await fetch(`${api}/api/runs/${encodeURIComponent(token)}`, { cache: 'no-store' });
  if (res.status === 404) notFound();
  if (!res.ok) throw new Error(`run API answered ${res.status}`);
  return <RunView initial={(await res.json()) as Run} />;
}
