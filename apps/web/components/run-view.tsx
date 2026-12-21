'use client';

import { useEffect, useState } from 'react';
import { isOpen, type Run, type RunEvent } from '@/lib/run';
import { Code } from './code';
import { Rich } from './rich';

type Step = Extract<RunEvent, { type: 'bisect_step' }>;
type TestRun = Extract<RunEvent, { type: 'test_run' }>;

const OUTCOME = {
  passed: { text: 'Passes', color: 'text-pass', bar: 'bg-pass' },
  failed: { text: 'Fails', color: 'text-fail', bar: 'bg-fail' },
  error: { text: 'Could not run', color: 'text-muted', bar: 'bg-idle' },
  timeout: { text: 'Timed out', color: 'text-muted', bar: 'bg-idle' },
};

function heading(run: Run) {
  const key = run.issue_key ?? 'This bug';
  if (isOpen(run)) return `Reproducing ${key}`;
  if (run.state === 'TASK_STATE_CANCELED') return `${key} was canceled`;
  if (run.status === 'reproduced') return run.fix ? `${key} is reproduced, with a fix` : `${key} is reproduced`;
  if (run.status === 'needs_info') return `${key} needs more detail`;
  if (run.status === 'not_reproduced') return `${key} could not be reproduced`;
  return `${key} did not finish`;
}

/** Where in history each tested commit sits, oldest on the left. */
function History({ steps, culprit }: { steps: Step[]; culprit?: string }) {
  const placed = steps.filter((s): s is Step & { back: number } => s.back !== null);
  if (placed.length === 0) return null;
  const far = Math.max(1, ...placed.map((s) => s.back));
  return (
    <figure className="my-10">
      <div className="relative mx-1 h-28" aria-hidden>
        <div className="absolute inset-x-0 top-1/2 h-px bg-rule" />
        {[...new Map(placed.map((s) => [s.commit, s])).values()].map((s) => (
          <span
            key={s.commit}
            style={{ left: `${100 - (s.back / far) * 100}%` }}
            className={`absolute top-1/2 w-1.5 -translate-1/2 rounded-[2px] ${OUTCOME[s.outcome].bar} ${
              s.commit === culprit ? 'h-full' : 'h-1/2'
            }`}
          />
        ))}
      </div>
      <figcaption className="flex justify-between text-muted">
        <span>{far} commits ago</span>
        <span>Reported commit</span>
      </figcaption>
    </figure>
  );
}

export function RunView({ initial }: { initial: Run }) {
  const [run, setRun] = useState(initial);
  const open = isOpen(run);

  useEffect(() => {
    if (!open) return;
    const t = setInterval(async () => {
      const res = await fetch(`/api/runs/${initial.id}`).catch(() => null);
      if (res?.ok) setRun(await res.json());
    }, 2000);
    return () => clearInterval(t);
  }, [open, initial.id]);

  const steps = run.events.filter((e): e is Step => e.type === 'bisect_step');
  const tests = run.events.filter((e): e is TestRun => e.type === 'test_run');
  const { culprit, fix, test } = run;

  return (
    <article className="max-w-4xl pt-10">
      <h1 className="text-4xl sm:text-5xl">{heading(run)}</h1>
      <p className="mt-5 max-w-2xl text-lg" aria-live="polite">
        <Rich text={open ? `${run.status_text}.` : (run.summary ?? run.status_text)} />
      </p>
      {run.question && <p className="mt-4 max-w-2xl text-lg font-medium">{run.question}</p>}
      {run.pr_url && (
        <a href={run.pr_url} className="mt-6 inline-block rounded-md bg-ink px-4 py-2 font-medium text-page">
          Open pull request
        </a>
      )}

      <History steps={steps} culprit={culprit?.commit} />

      {culprit && (
        <section className="mt-10">
          <h2 className="text-2xl">The commit that broke it</h2>
          <p className="mt-3 text-lg">
            <code className="font-mono text-fail">{culprit.commit.slice(0, 10)}</code> {culprit.message}, by {culprit.author}
          </p>
          <p className="mt-2 max-w-2xl">
            <Rich text={culprit.reason} />
          </p>
          <p className="mt-2 text-muted">
            Found in {culprit.steps} test runs with {culprit.confidence} confidence.
          </p>
        </section>
      )}

      {test && (
        <section className="mt-12">
          <h2 className="mb-3 text-2xl">The failing test</h2>
          <Code text={test.content} />
          <p className="mt-3 text-muted">
            Saved as <code className="font-mono">{test.path}</code>. Run it with{' '}
            <code className="font-mono wrap-anywhere">{test.command}</code>
          </p>
        </section>
      )}

      {fix && (
        <section className="mt-12">
          <h2 className="text-2xl">The fix</h2>
          <p className="mt-3 mb-4 max-w-2xl">
            <Rich text={fix.explanation} />
          </p>
          <Code text={fix.diff} diff />
          <p className="mt-3 text-muted">
            The failing test now passes.{' '}
            {fix.suite_passes === true && 'The existing tests still pass.'}
            {fix.suite_passes === false && 'Some existing tests fail, so review this one closely.'}
            {fix.suite_passes === null && 'The existing tests were not run.'}
          </p>
        </section>
      )}

      {tests.length > 0 && (
        <section className="mt-12">
          <h2 className="mb-3 text-2xl">Every test run</h2>
          <ol className="border-t border-rule">
            {tests.map((t) => (
              <li key={t.seq} className="border-b border-rule">
                <details>
                  <summary className="flex cursor-pointer items-baseline gap-4 py-2.5">
                    <code className="font-mono">{t.commit.slice(0, 10)}</code>
                    <span className={`flex-1 ${OUTCOME[t.outcome].color}`}>{OUTCOME[t.outcome].text}</span>
                    <span className="text-muted tabular-nums">{t.duration_s.toFixed(1)} s</span>
                  </summary>
                  <div className="pb-4">
                    <Code text={t.output_tail || 'No output'} />
                  </div>
                </details>
              </li>
            ))}
          </ol>
        </section>
      )}

      {!open && run.duration_s !== null && (
        <p className="mt-8 text-muted">
          The whole run took {Math.round(run.duration_s)} seconds and ${run.cost_usd.toFixed(4)} of model time.
        </p>
      )}
    </article>
  );
}
