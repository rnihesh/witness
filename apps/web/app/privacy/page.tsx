import type { Metadata } from 'next';

export const metadata: Metadata = { title: 'Privacy' };

const ITEMS = [
  ['Your code', 'Cloned for one run into its own sandbox and deleted when the run ends. Parts of the code and the issue text go to the model provider (Anthropic or OpenAI) to write the test and fix.'],
  ['Your issues', 'Witness reads the issue you start it on, with the access of the person who started it. It stores the issue key and the result.'],
  ['Results', 'The test, the fix, test output and the commit found are kept so the run page works. Anyone with the full address of a run page can open it, and the address cannot be guessed.'],
  ['Who started a run', 'Not kept. Witness does not store Atlassian account ids or emails.'],
  ['Support messages', 'Kept so they can be answered, with the reply address you give, if any.'],
  ['Your Bitbucket token', 'Stored encrypted, used only to read the repository and open pull requests, and never shown again.'],
] as const;

export default function Page() {
  return (
    <div className="max-w-2xl pt-10">
      <h1 className="text-4xl sm:text-5xl">What Witness keeps</h1>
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
