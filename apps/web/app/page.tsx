import { Code } from '@/components/code';
import { FindTheCommit } from '@/components/find-the-commit';
import { Rich } from '@/components/rich';
import sample from '@/content/sample-run.json';
import Link from 'next/link';

const CHECKS = [
  ['The test has to fail twice', 'Witness runs it again itself and ignores what the model claims.'],
  ['It has to fail for the right reason', 'A second review rejects tests that are rigged, or that fail for anything but the reported symptom.'],
  ['The breaking commit is run again', 'It must fail, and the commit before it must pass, in fresh runs.'],
  ['The merge check keeps its own copy', 'A pull request cannot pass by editing or deleting the test. Bitbucket blocks the merge until the original passes.'],
] as const;

export default function Home() {
  return (
    <>
      <section className="pt-10 sm:pt-16">
        <h1 className="max-w-4xl text-4xl sm:text-6xl">
          Assign a Jira bug. Get a failing test, the commit that broke it, and a fix.
        </h1>
        <p className="mt-6 max-w-2xl text-lg text-muted">
          Witness works on your real code in a private sandbox, then opens a Bitbucket pull request your team can review.
        </p>
        <div className="mt-12">
          <FindTheCommit messages={sample.messages} culprit={sample.culpritIndex} recorded={sample.recorded} />
        </div>
      </section>

      <section className="mt-28">
        <h2 className="max-w-2xl text-3xl sm:text-4xl">What came back for that bug</h2>
        <p className="mt-4 max-w-2xl text-lg">
          The report said: “{sample.report}” This is the recorded run on our small sample shop. It took{' '}
          {Math.round(sample.duration_s)} seconds.
        </p>
        <div className="mt-10 grid gap-10 lg:grid-cols-2">
          <div className="min-w-0">
            <h3 className="mb-3 text-xl">A test that fails because of the bug</h3>
            <Code text={sample.test} />
          </div>
          <div className="min-w-0">
            <h3 className="mb-3 text-xl">A fix that makes it pass</h3>
            <Code text={sample.diff} diff />
          </div>
        </div>
        <p className="mt-8 max-w-3xl text-lg">
          Broken by <code className="font-mono text-fail">{sample.culprit.commit.slice(0, 10)}</code>{' '}
          {sample.culprit.message}, by {sample.culprit.author}. <Rich text={sample.culprit.reason} />
        </p>
      </section>

      <section className="mt-28">
        <h2 className="max-w-2xl text-3xl sm:text-4xl">Nothing is taken on trust</h2>
        <dl className="mt-8 max-w-4xl">
          {CHECKS.map(([name, text]) => (
            <div key={name} className="grid gap-1 border-t border-rule py-5 sm:grid-cols-[2fr_3fr] sm:gap-8">
              <dt className="text-lg font-semibold">{name}</dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
        <Link href="/install" className="mt-8 inline-block rounded-md bg-ink px-5 py-2.5 font-medium text-page">
          Set up Witness
        </Link>
      </section>
    </>
  );
}
