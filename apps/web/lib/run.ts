type Outcome = 'passed' | 'failed' | 'error' | 'timeout';

export type RunEvent = { seq: number; ts: string } & (
  | { type: 'stage'; stage: string; message: string }
  | { type: 'log'; message: string }
  | { type: 'test_run'; commit: string; outcome: Outcome; duration_s: number; output_tail: string }
  | { type: 'bisect_step'; commit: string; outcome: Outcome; back: number | null }
  | { type: 'test_written' | 'culprit' | 'fix' | 'result' | 'error' }
);

export type Run = {
  id: string;
  issue_key: string | null;
  state: string;
  status_text: string;
  created_at: string;
  pr_url: string | null;
  status: 'reproduced' | 'not_reproduced' | 'needs_info' | 'error' | null;
  summary: string | null;
  question: string | null;
  test: { path: string; content: string; command: string } | null;
  culprit: {
    commit: string; author: string; message: string; confidence: string; steps: number; reason: string;
  } | null;
  fix: { diff: string; explanation: string; repro_passes: boolean; suite_passes: boolean | null } | null;
  duration_s: number | null;
  cost_usd: number;
  events: RunEvent[];
};

export const isOpen = (r: Run) => r.state === 'TASK_STATE_WORKING' || r.state === 'TASK_STATE_SUBMITTED';
