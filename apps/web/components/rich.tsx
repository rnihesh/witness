/** Model text with `backticks` shown as code. */
export function Rich({ text }: { text: string }) {
  return text.split('`').map((s, i) =>
    i % 2 ? (
      <code key={i} className="rounded bg-raised px-1 py-0.5 font-mono text-[0.88em]">
        {s}
      </code>
    ) : (
      s
    ),
  );
}
