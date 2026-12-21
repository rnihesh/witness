import type { Metadata } from 'next';

export const metadata: Metadata = { title: 'Terms' };

const ITEMS = [
  ['What it is', 'Witness is a free tool built for Atlassian Codegeist 2026. It runs on a best effort basis, with no uptime promise, and it may change or stop.'],
  ['What it does to your repository', 'Witness only adds a new branch and opens a pull request. It never pushes to your main branch or merges anything. Review every change before you merge it.'],
  ['Limits', 'Each Jira site gets a small number of runs per day so the service stays free. Runs that use too much time are stopped.'],
  ['Your data', 'See the privacy page for what Witness keeps. You can ask for your site\'s data to be deleted through the support page.'],
  ['No warranty', 'Witness is provided as is. Tests and fixes are written by an AI model and can be wrong. You are responsible for what you merge.'],
] as const;

export default function Page() {
  return (
    <div className="max-w-2xl pt-10">
      <h1 className="text-4xl sm:text-5xl">Terms of use</h1>
      <dl className="mt-10">
        {ITEMS.map(([name, text]) => (
          <div key={name} className="border-t border-rule py-6">
            <dt className="text-xl font-semibold">{name}</dt>
            <dd className="mt-2">{text}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
