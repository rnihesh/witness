import { invokeRemote } from '@forge/bridge';

export type Run = {
  id: string;
  issue_key: string;
  state: string;
  status_text: string;
  created_at: string;
  pr_url: string | null;
  status: 'reproduced' | 'not_reproduced' | 'needs_info' | 'error' | null;
  summary: string | null;
  question: string | null;
  test: { path: string; content: string; command: string; language: string } | null;
  culprit: { commit: string; author: string; message: string; confidence: string; steps: number; reason: string } | null;
  fix: { explanation: string; suite_passes: boolean | null } | null;
  duration_s: number | null;
  url: string;
};

export type Config = {
  bitbucket_workspace: string | null;
  has_bitbucket_token: boolean;
  default_repo: string | null;
  project_repos: Record<string, string>;
  fix: boolean;
  open_pr: boolean;
};

/** POST to the Witness server through Forge, which signs the call. Throws the server's own message on failure. */
export async function call<T>(path: string, body: object = {}): Promise<T> {
  const res = await invokeRemote({ path, method: 'POST', body });
  if (res.status >= 300) {
    const detail = (res.body as { detail?: unknown } | undefined)?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Witness answered with status ${res.status}.`);
  }
  return res.body as T;
}

export const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
