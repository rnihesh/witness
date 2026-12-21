'use client';

import { useEffect, useRef, useState } from 'react';

type Props = {
  /** Commits oldest first. The test passes before `culprit` and fails from it on. */
  messages: string[];
  culprit: number;
  /** Positions Witness tested, in order, from the recorded run. */
  recorded: number[];
};

/** Find the commit that broke the test, by hand or by replaying what Witness did. */
export function FindTheCommit({ messages, culprit, recorded }: Props) {
  const [tested, setTested] = useState<number[]>([]);
  const [replaying, setReplaying] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval>>(undefined);
  useEffect(() => () => clearInterval(timer.current), []);

  const last = messages.length - 1;
  const fails = (i: number) => i >= culprit;
  const good = Math.max(-1, ...tested.filter((i) => !fails(i)));
  const bad = Math.min(last, ...tested.filter(fails));
  const found = bad - good === 1;
  const latest = tested.at(-1);

  const replay = () => {
    clearInterval(timer.current);
    setTested([]);
    setReplaying(true);
    let n = 0;
    timer.current = setInterval(() => {
      n += 1;
      setTested(recorded.slice(0, n));
      if (n === recorded.length) {
        clearInterval(timer.current);
        setReplaying(false);
      }
    }, 650);
  };

  const reset = () => {
    clearInterval(timer.current);
    setReplaying(false);
    setTested([]);
  };

  let line = `One of these ${messages.length} commits broke a price. Pick one to run the test on it.`;
  if (found) line = `Commit ${culprit + 1}, "${messages[culprit]}", broke it. Found in ${tested.length} test runs.`;
  else if (latest !== undefined)
    line = fails(latest)
      ? `The test fails on commit ${latest + 1}. The bug was already there, so look further left.`
      : `The test passes on commit ${latest + 1}. The bug came later, so look further right.`;

  return (
    <div>
      <div className="flex h-36 items-center sm:h-44" role="group" aria-label="Commits, oldest first">
        {messages.map((m, i) => {
          const seen = tested.includes(i);
          const ruledOut = i <= good || i > bad;
          const look = found && i === culprit ? 'h-full bg-fail'
            : seen ? `h-3/5 ${fails(i) ? 'bg-fail' : 'bg-pass'}`
            : `h-2/5 bg-idle group-hover:h-1/2 ${ruledOut ? 'opacity-35' : ''}`;
          return (
            <button
              key={i}
              type="button"
              title={`Commit ${i + 1}: ${m}`}
              aria-label={`Run the test on commit ${i + 1}${seen ? (fails(i) ? ', fails' : ', passes') : ''}`}
              disabled={replaying || found || seen}
              onClick={() => setTested([...tested, i])}
              className="group flex h-full flex-1 items-center justify-center disabled:cursor-default"
            >
              <span className={`w-[55%] rounded-[2px] transition-all duration-300 ${look}`} />
            </button>
          );
        })}
      </div>
      <div className="mt-2 flex justify-between text-muted">
        <span>Oldest commit</span>
        <span>Today, with the bug</span>
      </div>
      <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p aria-live="polite" className="max-w-xl text-lg">
          {line}
        </p>
        <div className="flex shrink-0 gap-3">
          {tested.length > 0 && !replaying && (
            <button type="button" onClick={reset} className="px-3 py-2 text-link underline-offset-4 hover:underline">
              Start over
            </button>
          )}
          <button
            type="button"
            onClick={replay}
            disabled={replaying}
            className="rounded-md bg-ink px-4 py-2 font-medium text-page disabled:opacity-60"
          >
            Watch Witness find it
          </button>
        </div>
      </div>
    </div>
  );
}
