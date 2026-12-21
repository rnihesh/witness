import { useCallback, useEffect, useState } from 'react';
import ForgeReconciler, {
  Button, Code, CodeBlock, Inline, Link, Lozenge, SectionMessage, Spinner, Stack, Strong, Text, useProductContext,
} from '@forge/react';
import { call, message, type Run } from './api';
import { rich } from './rich';

const OPEN_STATES = ['TASK_STATE_WORKING', 'TASK_STATE_SUBMITTED'];
const isOpen = (r?: Run) => !!r && OPEN_STATES.includes(r.state);

function Status({ run }: { run: Run }) {
  if (isOpen(run)) return <Lozenge appearance="inprogress">Running</Lozenge>;
  if (run.state === 'TASK_STATE_CANCELED') return <Lozenge>Canceled</Lozenge>;
  if (run.status === 'reproduced') return <Lozenge appearance="success">Reproduced</Lozenge>;
  if (run.status === 'needs_info') return <Lozenge appearance="moved">Needs detail</Lozenge>;
  if (run.status === 'not_reproduced') return <Lozenge>Not reproduced</Lozenge>;
  return <Lozenge appearance="removed">Did not finish</Lozenge>;
}

function Details({ run }: { run: Run }) {
  return (
    <Stack space="space.150">
      <Inline space="space.100" alignBlock="center">
        <Status run={run} />
        {isOpen(run) && <Spinner size="small" />}
        {isOpen(run) && <Text>{run.status_text}</Text>}
      </Inline>
      {!isOpen(run) && <Text>{rich(run.summary ?? run.status_text)}</Text>}
      {run.question && (
        <SectionMessage appearance="information" title="Question for the reporter">
          <Text>{run.question}</Text>
        </SectionMessage>
      )}
      {run.culprit && (
        <Text>
          <Strong>Broken by </Strong>
          <Code>{run.culprit.commit.slice(0, 10)}</Code> {run.culprit.message} ({run.culprit.author},{' '}
          {run.culprit.confidence} confidence). {rich(run.culprit.reason)}
        </Text>
      )}
      {run.fix && (
        <Text>
          <Strong>Fix: </Strong>
          {rich(run.fix.explanation)}
        </Text>
      )}
      {run.test && (
        <Stack space="space.050">
          <Text>
            Failing test <Code>{run.test.path}</Code>
          </Text>
          <CodeBlock text={run.test.content} language={run.test.language as never} />
        </Stack>
      )}
      <Inline space="space.200">
        {run.pr_url && (
          <Link href={run.pr_url} openNewTab>
            Open pull request
          </Link>
        )}
        <Link href={run.url} openNewTab>
          See every test run
        </Link>
      </Inline>
    </Stack>
  );
}

function Panel() {
  const ctx = useProductContext();
  const issueKey = (ctx?.extension as { issue?: { key?: string } } | undefined)?.issue?.key;
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    if (!issueKey) return;
    try {
      setRuns(await call<Run[]>('/forge/issue-runs', { issue_key: issueKey }));
      setError(null);
    } catch (e) {
      setError(message(e));
    }
  }, [issueKey]);

  useEffect(() => {
    void load();
  }, [load]);

  const latest = runs?.[0];
  const open = isOpen(latest);
  useEffect(() => {
    if (!open) return;
    const t = setInterval(() => void load(), 4000);
    return () => clearInterval(t);
  }, [open, load]);

  const start = async () => {
    setStarting(true);
    try {
      await call('/forge/start-run', { issue_key: issueKey });
      await load();
    } catch (e) {
      setError(message(e));
    } finally {
      setStarting(false);
    }
  };

  if (!runs && !error) return <Spinner label="Loading Witness runs" />;
  return (
    <Stack space="space.200">
      {error && (
        <SectionMessage appearance="error">
          <Text>{error}</Text>
        </SectionMessage>
      )}
      {latest ? (
        <Details run={latest} />
      ) : (
        <Text>
          Witness turns this bug into a failing test, finds the commit that broke it, and opens a pull request. Start it
          here or assign the issue to Witness.
        </Text>
      )}
      {!open && (
        <Inline>
          <Button appearance={latest ? 'default' : 'primary'} onClick={start} isDisabled={starting || !issueKey}>
            {latest ? 'Reproduce again' : 'Reproduce this bug'}
          </Button>
        </Inline>
      )}
    </Stack>
  );
}

ForgeReconciler.render(<Panel />);
