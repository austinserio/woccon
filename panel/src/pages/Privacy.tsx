import { ReactNode } from "react";
import { PageHeader } from "../components/ui";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel-card p-6 space-y-3">
      <h2 className="text-lg font-medium text-render-text">{title}</h2>
      {children}
    </section>
  );
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="underline hover:text-white">
      {children}
    </a>
  );
}

export default function Privacy() {
  return (
    <div>
      <PageHeader title="Privacy" subtitle="Last updated December 31, 2026" />

      <div className="max-w-2xl space-y-4 text-sm leading-relaxed text-render-muted">
        <Section title="Visits to this site">
          <p>
            We use Google Analytics to see which parts of this site people use and where they get
            stuck. It records:
          </p>
          <ul className="list-disc pl-5 space-y-1">
            <li>the pages you open, how long you stay and how far you scroll</li>
            <li>
              what you click, such as a word you open, a pronunciation you play, a tab, a filter or
              a link
            </li>
            <li>what you type in the search boxes on the public pages</li>
            <li>whether you start or send a form, but not what you type in it</li>
            <li>your approximate location, device and browser, and the site you came from</li>
          </ul>
          <p>
            We don't send Google your name, email address or account, and we have turned off its
            advertising features. Please don't type personal information in the search boxes.
          </p>
        </Section>

        <Section title="The chat">
          <p>
            What you type in the chat is sent to our server and to the AI service that writes the
            answers, which runs on Microsoft Azure. We don't save conversations or send them to
            Google Analytics. Our server forgets yours after an hour without a message, or sooner
            when it's busy. Your browser keeps a copy until you close the tab or start over. If
            something goes wrong, our error log may keep part of an answer.
          </p>
          <p>
            We also count messages from each internet address for up to a day, to stop anyone
            overloading the chat. Please don't type personal information in it.
          </p>
        </Section>

        <Section title="Cookies">
          <p>
            Google Analytics stores cookies in your browser so it can tell a returning visitor from
            a new one. They last up to two years. You can block or delete them in your browser's
            settings, or use{" "}
            <ExternalLink href="https://tools.google.com/dlpage/gaoptout">
              Google's opt-out add-on
            </ExternalLink>
            , and the site will still work. Google explains{" "}
            <ExternalLink href="https://policies.google.com/technologies/partner-sites">
              how it uses this information
            </ExternalLink>
            .
          </p>
        </Section>

        <Section title="If you have an account">
          <p>
            We keep your name, your email address and a record of the changes you make to the
            language data. Your password is stored only in scrambled form. None of this goes to
            Google Analytics.
          </p>
        </Section>
      </div>
    </div>
  );
}
