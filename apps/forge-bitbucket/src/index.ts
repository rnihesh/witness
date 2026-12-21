import { asApp, invokeRemote, route } from '@forge/api';
import Resolver from '@forge/resolver';

type PullRequest = {
  title: string;
  source: { branch: { name: string }; commit: { hash: string }; repository: { full_name: string } | null };
  destination: { repository: { full_name: string } };
};

type CheckEvent = { workspace: { uuid: string }; repository: { uuid: string }; pullrequest: { id: number } };

/**
 * Pull request facts come from Bitbucket itself, read as the app, so nobody can claim another repository or commit
 * by editing a request.
 */
async function describe(workspace: string, repo: string, id: number) {
  const res = await asApp().requestBitbucket(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${id}`);
  if (!res.ok) throw new Error(`Bitbucket answered ${res.status} for pull request ${id}`);
  const pr = (await res.json()) as PullRequest;
  return {
    repo: pr.destination.repository.full_name,
    source_repo: pr.source.repository?.full_name ?? pr.destination.repository.full_name,
    pr_id: id,
    commit: pr.source.commit.hash,
    branch: pr.source.branch.name,
    title: pr.title,
  };
}

async function ask(path: string, body: object) {
  const res = await invokeRemote('witness-api', {
    path,
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Witness answered ${res.status}`);
  return res.json();
}

export async function mergeCheck(event: CheckEvent): Promise<{ success: boolean; message: string }> {
  try {
    const pr = await describe(event.workspace.uuid, event.repository.uuid, event.pullrequest.id);
    return (await ask('/bitbucket/merge-check', pr)) as { success: boolean; message: string };
  } catch (e) {
    console.error(e);
    return { success: false, message: 'Witness could not run the reproduction test. Re-run this check.' };
  }
}

const r = new Resolver();
r.define('pr', async ({ context }) => {
  const ext = context.extension as { repository: { uuid: string }; pullRequest: { id: number } };
  const workspace = (context as { workspaceId?: string }).workspaceId;
  if (!workspace) throw new Error('No workspace in the Bitbucket context');
  return ask('/bitbucket/pull-request', await describe(workspace, ext.repository.uuid, ext.pullRequest.id));
});
export const resolver = r.getDefinitions();
