'use client';

import { useState } from 'react';

type State = 'idle' | 'sending' | 'sent' | 'error';

export function SupportForm() {
  const [state, setState] = useState<State>('idle');
  const [error, setError] = useState('');

  async function send(form: FormData) {
    setState('sending');
    const res = await fetch('/api/support', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ message: form.get('message'), reply_to: form.get('reply_to') || null }),
    }).catch(() => null);
    if (res?.ok) return setState('sent');
    setError(
      res?.status === 429
        ? 'Too many messages from your network. Try again in an hour.'
        : res?.status === 422
          ? 'Write at least 10 characters.'
          : 'The message did not go through. Try again in a minute.',
    );
    setState('error');
  }

  if (state === 'sent') return <p className="mt-10 text-xl font-semibold text-pass">Message sent. Thanks.</p>;

  return (
    <form action={send} className="mt-10 flex flex-col gap-6">
      <label className="flex flex-col gap-2">
        <span className="font-semibold">What happened</span>
        <textarea
          name="message"
          required
          minLength={10}
          maxLength={4000}
          rows={7}
          className="rounded-md border border-rule bg-page p-3"
        />
      </label>
      <label className="flex flex-col gap-2">
        <span className="font-semibold">Where to reply (optional)</span>
        <input name="reply_to" maxLength={200} className="rounded-md border border-rule bg-page p-3" />
      </label>
      {state === 'error' && <p className="text-fail">{error}</p>}
      <button
        type="submit"
        disabled={state === 'sending'}
        className="self-start rounded-md bg-ink px-5 py-3 font-semibold text-page disabled:opacity-60"
      >
        {state === 'sending' ? 'Sending' : 'Send message'}
      </button>
    </form>
  );
}
