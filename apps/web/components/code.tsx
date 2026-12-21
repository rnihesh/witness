const LINE: Record<string, string> = { '+': 'text-pass', '-': 'text-fail', '@': 'text-muted' };

export function Code({ text, diff = false }: { text: string; diff?: boolean }) {
  return (
    <pre className="overflow-x-auto rounded-md bg-raised p-4 font-mono text-[0.82rem] leading-relaxed" tabIndex={0}>
      {diff
        ? text.trim().split('\n').map((l, i) => (
            <span key={i} className={`block ${LINE[l[0] ?? ''] ?? ''}`}>
              {l || ' '}
            </span>
          ))
        : text.trim()}
    </pre>
  );
}
