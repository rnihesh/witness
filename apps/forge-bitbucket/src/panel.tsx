import { useEffect, useState } from 'react';
import { invoke } from '@forge/bridge';
import ForgeReconciler, {
  Code, CodeBlock, Inline, Link, Lozenge, SectionMessage, Spinner, Stack, Strong, Text,
} from '@forge/react';
import { rich } from './rich';

type Data = {
  run: {
    issue_key: string;
    summary: string | null;
    url: string;
    test: { path: string; content: string; language: string } | null;
    culprit: { commit: string; author: string; message: string; confidence: string; reason: string } | null;
  } | null;
  check: { state: 'running' | 'passed' | 'failed' | 'error'; commit: string } | null;
};

const CHECK = {
  running: { look: 'inprogress', label: 'Test is running' },
  passed: { look: 'success', label: 'Test passes' },
  failed: { look: 'removed', label: 'Test still fails' },
  error: { look: 'moved', label: 'Test could not run' },
} as const;

function Panel() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    invoke<Data>('pr').then((d) => setData(d as Data), () => setError(true));
  }, []);

  if (error) {
    return (
      <SectionMessage appearance="error">
        <Text>Witness could not load this pull request. Reload the page to try again.</Text>
      </SectionMessage>
    );
  }
  if (!data) return <Spinner label="Loading Witness" />;
  if (!data.run) {
    return <Text>No reproduced bug is linked here. Put the Jira issue key in the title or branch name to link one.</Text>;
  }
  const { run, check } = data;
  return (
    <Stack space="space.150">
      <Inline space="space.100" alignBlock="center">
        <Strong>{run.issue_key}</Strong>
        {check && <Lozenge appearance={CHECK[check.state].look}>{CHECK[check.state].label}</Lozenge>}
        {check && <Code>{check.commit.slice(0, 10)}</Code>}
      </Inline>
      {run.summary && <Text>{rich(run.summary)}</Text>}
      {run.culprit && (
        <Text>
          <Strong>Broken by </Strong>
          <Code>{run.culprit.commit.slice(0, 10)}</Code> {run.culprit.message} ({run.culprit.author},{' '}
          {run.culprit.confidence} confidence). {rich(run.culprit.reason)}
        </Text>
      )}
      {run.test && <CodeBlock text={run.test.content} language={run.test.language as never} />}
      <Link href={run.url} openNewTab>
        See every test run
      </Link>
    </Stack>
  );
}

ForgeReconciler.render(<Panel />);
