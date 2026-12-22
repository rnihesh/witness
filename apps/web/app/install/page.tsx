import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = { title: 'Set up' };

const jira = process.env.NEXT_PUBLIC_JIRA_INSTALL_URL;
const bitbucket = process.env.NEXT_PUBLIC_BITBUCKET_INSTALL_URL;

function Install({ href, children }: { href?: string; children: ReactNode }) {
  if (!href) return <p className="mt-3 text-muted">The install link is not public yet.</p>;
  return (
    <a href={href} className="mt-4 inline-block rounded-md bg-ink px-4 py-2 font-medium text-page">
      {children}
    </a>
  );
}

function Step({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li className="border-t border-rule py-8">
      <h2 className="text-2xl">{title}</h2>
      <div className="mt-3 space-y-3">{children}</div>
    </li>
  );
}

export default function Page() {
  return (
    <div className="max-w-2xl pt-10">
      <h1 className="text-4xl sm:text-5xl">Set up Witness</h1>
      <p className="mt-5 mb-10 text-lg">You need to be a Jira admin. The merge check also needs a Bitbucket admin.</p>
      <ol>
        <Step title="Add Witness to Jira">
          <p>Choose your site and approve the access it asks for: reading issues and adding comments.</p>
          <Install href={jira}>Add to Jira</Install>
        </Step>
        <Step title="Connect your code">
          <p>
            In Bitbucket, open the repository settings and create an access token that can write to repositories and pull
            requests. In Jira, open the Witness settings under Apps, paste the token and enter the repository as{' '}
            <code className="font-mono">workspace/repository</code>.
          </p>
          <p>Only want to try it? Enter the https address of any public git repository. You get everything but the pull request.</p>
        </Step>
        <Step title="Assign a bug">
          <p>
            Open a bug and assign it to Witness, or press “Reproduce this bug” in the Witness panel. Progress shows on the
            issue, and the result arrives as a comment from Witness with a link to the full run.
          </p>
          <p>
            Assigning to an agent needs Rovo on your site. Without Rovo, the panel button does the same job.
          </p>
        </Step>
        <Step title="Block merges until the bug is fixed">
          <p>
            Add Witness to your Bitbucket workspace, turn on custom merge checks in the workspace settings, then add
            “Witness reproduction test” to the repository. It reports pass or fail on every pull request that names the
            bug. On Bitbucket Premium, mark it required and it blocks the merge until the test passes.
          </p>
          <Install href={bitbucket}>Add to Bitbucket</Install>
        </Step>
      </ol>
    </div>
  );
}
