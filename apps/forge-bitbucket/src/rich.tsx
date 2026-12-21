import { Code } from '@forge/react';

/** Model text with `backticks` shown as code. */
export const rich = (text: string) => text.split('`').map((s, i) => (i % 2 ? <Code key={i}>{s}</Code> : s));
