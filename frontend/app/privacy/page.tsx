import type { Metadata } from "next";

// 2026-11-29 (WhatsApp Release 1): the privacy policy Meta asks for before
// the MathPath Updates app is published. Public, no login. Plain and short:
// what MathPath keeps, why, who it is shared with, and how to stop WhatsApp
// messages.
export const metadata: Metadata = {
  title: "Privacy Policy",
  description: "How MathPath, a brand of BGM Enterprise, uses student and parent information.",
};

const UPDATED = "29 November 2026";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="text-xl font-black text-slate-950">{title}</h2>
      <div className="mt-2 grid gap-3 text-[15px] leading-7 text-slate-700">{children}</div>
    </section>
  );
}

export default function PrivacyPolicyPage() {
  return (
    <main className="min-h-screen bg-white px-4 py-10 sm:px-6">
      <article className="mx-auto max-w-2xl">
        <p className="text-sm font-black text-emerald-700">MathPath</p>
        <h1 className="mt-1 text-3xl font-black text-slate-950">Privacy Policy</h1>
        <p className="mt-2 text-sm font-semibold text-slate-500">Last updated {UPDATED}</p>

        <Section title="Who we are">
          <p>
            MathPath (“we”) is an abacus and mental mathematics programme run by BGM Enterprise, Gr Floor, Shop No ANR018, Astra Tower,
            Action Area-IIC, New Town, Kolkata, West Bengal 700161, India. This policy covers the MathPath learning platform at
            mock.mathpath.in and the messages we send to parents.
          </p>
        </Section>

        <Section title="What we keep">
          <ul className="list-disc space-y-1 pl-5">
            <li>Student details given at admission: name, date of birth, photo, school, centre, level and teacher.</li>
            <li>Parent details: names, mobile and WhatsApp numbers, email addresses and address.</li>
            <li>Learning records: practice, assessments, mock exams, results and progress reports.</li>
            <li>Fee records: invoices, payments, money receipts and payment references.</li>
            <li>For WhatsApp: the messages we send, their delivery status, and any message a parent sends to our WhatsApp number.</li>
          </ul>
        </Section>

        <Section title="Why we use it">
          <ul className="list-disc space-y-1 pl-5">
            <li>To teach: to set practice and tests, track progress and share reports with parents.</li>
            <li>To run fees: to issue tax invoices and receipts, record payments and remind parents of dues.</li>
            <li>To keep parents informed on WhatsApp, as described below.</li>
          </ul>
          <p>We do not sell personal information, and we do not use it for advertising.</p>
        </Section>

        <Section title="WhatsApp messages">
          <p>
            With a parent&apos;s consent, given at admission or to the centre, we send updates from our WhatsApp Business number
            +91 89810 13400: tax invoices and money receipts (with the PDF), fee reminders, and updates on the student&apos;s learning.
            We never send advertising on this number.
          </p>
          <p>
            Messages are delivered through the WhatsApp Business Platform of Meta Platforms, Inc., which handles them under the
            WhatsApp Business terms and Meta&apos;s privacy policy. This number sends updates only: a message sent to it is kept
            with the student&apos;s records and gets an automatic reply with the centre&apos;s phone number.
          </p>
          <p>
            To stop WhatsApp updates at any time, reply <strong>STOP</strong> to any message, or tell the centre. Reply
            <strong> START</strong> to receive them again.
          </p>
        </Section>

        <Section title="Who else sees it">
          <ul className="list-disc space-y-1 pl-5">
            <li>Meta (WhatsApp), to deliver WhatsApp messages.</li>
            <li>Razorpay, to take fee payments online, when a parent chooses to pay online.</li>
            <li>Our email provider, to send progress reports by email.</li>
            <li>Our hosting provider, which stores the platform&apos;s data in India.</li>
            <li>Government authorities, where the law requires it (for example GST records).</li>
          </ul>
        </Section>

        <Section title="How long we keep it">
          <p>
            Learning records are kept while the student is with MathPath and for a reasonable time afterwards. Invoices and payment
            records are kept for as long as Indian tax law requires. WhatsApp delivery records are kept as a record of what was sent.
          </p>
        </Section>

        <Section title="Keeping it safe">
          <p>
            The platform is reached only over encrypted connections. Staff sign in with their own accounts, and admin accounts need a
            second step (a code from an authenticator app). Access is limited to the staff who need it.
          </p>
        </Section>

        <Section title="Your choices">
          <p>
            A parent can ask to see, correct or delete the information we hold about them or their child, or withdraw consent for
            WhatsApp messages, by contacting us below. Some records (such as tax invoices) must be kept by law.
          </p>
        </Section>

        <Section title="Contact">
          <p>
            BGM Enterprise (MathPath)<br />
            Phone: +91 79809 18759<br />
            Email: bgmenterprisekol@gmail.com
          </p>
        </Section>
      </article>
    </main>
  );
}
