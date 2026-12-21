'use client';

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="pt-16">
      <h1 className="text-4xl">This page did not load</h1>
      <p className="mt-4 text-lg">The Witness server did not answer.</p>
      <button type="button" onClick={reset} className="mt-6 rounded-md bg-ink px-4 py-2 font-medium text-page">
        Try again
      </button>
    </div>
  );
}
