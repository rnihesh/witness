import { useEffect, useState } from 'react';
import ForgeReconciler, {
  Button, ButtonGroup, Heading, HelperMessage, Inline, Label, Link, SectionMessage, Spinner, Stack, Text, Textfield, Toggle,
} from '@forge/react';
import { call, message, type Config } from './api';

type Row = { project: string; repo: string };
type Note = { kind: 'success' | 'error'; text: string };

function Admin() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [token, setToken] = useState('');
  const [note, setNote] = useState<Note | null>(null);
  const [busy, setBusy] = useState(false);

  const show = (c: Config) => {
    setCfg(c);
    setRows(Object.entries(c.project_repos).map(([project, repo]) => ({ project, repo })));
  };

  useEffect(() => {
    call<Config>('/forge/config/get').then(show, (e) => setNote({ kind: 'error', text: message(e) }));
  }, []);

  if (!cfg) return note ? <Banner note={note} /> : <Spinner label="Loading settings" />;

  const set = (patch: Partial<Config>) => setCfg({ ...cfg, ...patch });
  const setRow = (i: number, patch: Partial<Row>) => setRows(rows.map((r, n) => (n === i ? { ...r, ...patch } : r)));

  const run = async (work: () => Promise<Note>) => {
    setBusy(true);
    setNote(null);
    try {
      setNote(await work());
    } catch (e) {
      setNote({ kind: 'error', text: message(e) });
    } finally {
      setBusy(false);
    }
  };

  const save = () =>
    run(async () => {
      const saved = await call<Config>('/forge/config/save', {
        default_repo: cfg.default_repo,
        bitbucket_token: token || null,
        project_repos: Object.fromEntries(rows.map((r) => [r.project, r.repo])),
        fix: cfg.fix,
        open_pr: cfg.open_pr,
      });
      show(saved);
      setToken('');
      return { kind: 'success', text: 'Settings saved.' };
    });

  const check = () =>
    run(async () => {
      const repos = [...new Set([cfg.default_repo, ...rows.map((r) => r.repo)].filter((r): r is string => !!r))];
      if (!repos.length) return { kind: 'error', text: 'Add a repository first.' };
      const results = await Promise.all(
        repos.map((repo) =>
          call<{ ok: boolean; message: string }>('/forge/config/check-repo', { repo, bitbucket_token: token || null }),
        ),
      );
      return {
        kind: results.every((r) => r.ok) ? 'success' : 'error',
        text: results.map((r, i) => `${repos[i]}: ${r.message}`).join('\n'),
      };
    });

  return (
    <Stack space="space.300">
      <Text>
        Connect the code behind your Jira projects. Witness clones the repository, runs tests in a private sandbox, and
        opens pull requests with the token you give it.
      </Text>
      {note && <Banner note={note} />}

      <Stack space="space.100">
        <Heading as="h3">Bitbucket</Heading>
        <Label labelFor="token">Access token</Label>
        <Textfield
          id="token"
          type="password"
          value={token}
          placeholder={cfg.has_bitbucket_token ? 'Saved. Type a new token to replace it.' : ''}
          onChange={(e) => setToken(e.target.value)}
        />
        <HelperMessage>
          A repository or workspace access token with repository write and pull request write permission. It is stored
          encrypted and never shown again.{' '}
          <Link href="https://support.atlassian.com/bitbucket-cloud/docs/access-tokens/" openNewTab>
            How to create one
          </Link>
        </HelperMessage>
      </Stack>

      <Stack space="space.100">
        <Heading as="h3">Repositories</Heading>
        <Label labelFor="default">Default repository</Label>
        <Textfield
          id="default"
          value={cfg.default_repo ?? ''}
          placeholder="workspace/repository"
          onChange={(e) => set({ default_repo: e.target.value })}
        />
        <HelperMessage>
          Used for every project without its own row below. A public git address also works, without pull requests.
        </HelperMessage>
        {rows.map((r, i) => (
          <Inline key={i} space="space.100" alignBlock="center">
            <Textfield
              aria-label="Project key"
              value={r.project}
              placeholder="SHOP"
              onChange={(e) => setRow(i, { project: e.target.value })}
            />
            <Textfield
              aria-label="Repository"
              value={r.repo}
              placeholder="workspace/repository"
              onChange={(e) => setRow(i, { repo: e.target.value })}
            />
            <Button appearance="subtle" onClick={() => setRows(rows.filter((_, n) => n !== i))}>
              Remove
            </Button>
          </Inline>
        ))}
        <Inline>
          <Button onClick={() => setRows([...rows, { project: '', repo: '' }])}>Add a project</Button>
        </Inline>
      </Stack>

      <Stack space="space.100">
        <Heading as="h3">After a bug is reproduced</Heading>
        <Inline space="space.100" alignBlock="center">
          <Toggle id="fix" isChecked={cfg.fix} onChange={() => set({ fix: !cfg.fix })} />
          <Label labelFor="fix">Write a fix</Label>
        </Inline>
        <Inline space="space.100" alignBlock="center">
          <Toggle id="pr" isChecked={cfg.open_pr} onChange={() => set({ open_pr: !cfg.open_pr })} />
          <Label labelFor="pr">Open a pull request</Label>
        </Inline>
      </Stack>

      <ButtonGroup>
        <Button appearance="primary" onClick={save} isDisabled={busy}>
          Save settings
        </Button>
        <Button onClick={check} isDisabled={busy}>
          Check repositories
        </Button>
      </ButtonGroup>
    </Stack>
  );
}

function Banner({ note }: { note: Note }) {
  return (
    <SectionMessage appearance={note.kind}>
      {note.text.split('\n').map((line) => (
        <Text key={line}>{line}</Text>
      ))}
    </SectionMessage>
  );
}

ForgeReconciler.render(<Admin />);
