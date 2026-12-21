import type { Metadata } from 'next';
import { SupportForm } from '@/components/support-form';

export const metadata: Metadata = { title: 'Support' };

export default function Page() {
  return (
    <div className="max-w-2xl pt-10">
      <h1 className="text-4xl sm:text-5xl">Get help with Witness</h1>
      <p className="mt-6 text-lg text-muted">
        Tell us what went wrong and include the run page link if you have one. Leave an email or Atlassian site address
        if you want a reply.
      </p>
      <SupportForm />
    </div>
  );
}
