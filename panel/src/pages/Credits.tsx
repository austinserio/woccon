import { ReactNode } from "react";
import { Fold } from "../components/reconstruction/Evidence";
import { Hero } from "../components/ui";
import { SOURCE_GROUPS } from "../creditSources";

const COUNT = SOURCE_GROUPS.reduce((n, g) => n + g.sources.length, 0);

const GROUP = ["Chief Cheryl Cail of the Waccamaw", "Chell Hatcher", "Rebecca Fecher", "Kevin Dyda", "Austin Serio"];

/** Dialects and who recorded whom: Rudes 2003, Catawba Phonemes, p. 221; Siebert's notes (n734375_p0002) agree on the last speakers. */
const SPEAKERS = [
  {
    dialect: "Esaw",
    people: [
      { name: "Robert Lee Harris", about: "1867–1954. Spoke with Albert Gatschet and Frank Siebert." },
      { name: "Chief Sam Blue", about: "Margaret Brown's son. Spoke with Frank Speck and Frank Siebert." },
      { name: "Susan Harris Owl", about: "Also called Mrs. Samson Owl. Told Frank Speck the stories printed in 1913." },
      { name: "John Brown", about: "Gave Oscar Lieber the words printed in 1858." },
      { name: "Ben Harris", about: "Spoke with Truman Michelson in 1913." },
      { name: "Billy Harris", about: "Spoke with Truman Michelson in 1913." },
    ],
  },
  {
    dialect: "Saraw",
    people: [{ name: "Margaret Wiley Brown", about: "1838–1922. Spoke with John Swanton and Frank Speck." }],
  },
  {
    dialect: "Saraw and Esaw",
    people: [
      { name: "Sally Brown Gordon", about: "1865–1952. Margaret Brown's daughter. Spoke mostly Saraw. Worked with John Swanton, Frank Speck and Frank Siebert." },
      { name: "John Brown, Jr.", about: "Margaret Brown's son. Spoke with John Swanton and Frank Speck." },
      { name: "Billy George", about: "Spoke with Albert Gatschet in 1881." },
      { name: "Taylor George", about: "Spoke with Truman Michelson in 1913." },
    ],
  },
  {
    dialect: "Dialect not recorded",
    people: [
      { name: "Nancy George, Nancy Harris, Lucinda Harris and Rhody Harris", about: "Spoke with Albert Gatschet in 1881." },
      { name: "Sarah Harris and Ep Harris", about: "Spoke with Truman Michelson in 1913." },
    ],
  },
];

const STEPS = [
  {
    title: "Gather what is known",
    text: "We are building one database of every known Woccon word and grammar rule, each with its source. It starts with the words John Lawson printed in 1709 and the community's own word list. Nothing goes in because an AI guessed it.",
  },
  {
    title: "Take the words apart",
    text: "Using the known Woccon rules, we split the recorded words into their smallest meaningful pieces.",
  },
  {
    title: "Test the pieces against Catawba and Saraw",
    text: "Catawba is the closest known relative of Woccon, and Saraw is one of its dialects. Their records can support a piece or count against it. Their words are kept apart and are never offered as Woccon.",
  },
  {
    title: "Work back to the older language",
    text: "We compare how Catawba, Saraw and Woccon each changed over time. That lets us work back toward the older language they share, as far as Proto-Catawban where the evidence allows.",
  },
  {
    title: "Rebuild missing words",
    text: "The pieces, and the sound changes that made Woccon its own language, are then used to suggest words nobody wrote down. Each suggestion shows its reasons, its sources and what counts against it.",
  },
  {
    title: "Leave the decision to people",
    text: "AI helps read the old books and handwritten cards. Linguists and the community judge the pieces and the suggested words, and a suggestion stays marked as one until they do.",
  },
];

function Section({ title, about, children }: { title: string; about?: ReactNode; children: ReactNode }) {
  return (
    <section className="mt-12">
      <h3 className="font-display text-xl font-medium tracking-tight text-render-text">{title}</h3>
      {about && <p className="mt-1.5 max-w-2xl text-[15px] leading-relaxed text-render-muted">{about}</p>}
      <div className="mt-5">{children}</div>
    </section>
  );
}

export default function Credits() {
  return (
    <div>
      <Hero title="Credits" about="How this project works, and the people and sources behind it.">
        <p className="mt-5 max-w-2xl text-[17px] leading-relaxed text-render-text">
          The only known list of Woccon words was printed in 1709. This project gathers everything known about the
          language, works out how its words were built, and uses that to help bring back words that were lost.
        </p>
      </Hero>

      <section>
        <h3 className="font-display text-xl font-medium tracking-tight text-render-text">How it works</h3>
        <ol className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.title} className="panel-card p-5">
              <p className="eyebrow">Step {i + 1}</p>
              <h4 className="mt-2 font-display text-[17px] font-medium text-render-text">{s.title}</h4>
              <p className="mt-1.5 text-sm leading-relaxed text-render-muted">{s.text}</p>
            </li>
          ))}
        </ol>
        <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-render-muted">
          The voice you hear on a word is made by a computer from the community's pronunciation guide. It isn't a
          recording of a speaker.
        </p>
      </section>

      <Section title="The people">
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="panel-card p-6">
            <p className="eyebrow">Language lead</p>
            <h4 className="mt-2 font-display text-xl font-medium tracking-tight text-render-text">Rebecca Fecher</h4>
            <p className="mt-2 text-[15px] leading-relaxed text-render-muted">
              Rebecca stewards the language and guides where the work goes next. The English-Woccon word list and the
              pronunciation and grammar guide are Rebecca's work.
            </p>
          </section>
          <section className="panel-card p-6">
            <p className="eyebrow">Linguist</p>
            <h4 className="mt-2 font-display text-xl font-medium tracking-tight text-render-text">Corey Roberts</h4>
            <p className="mt-2 text-[15px] leading-relaxed text-render-muted">
              Corey is Occaneechi, and a Siouan linguist who has done extensive work on Tutelo, including{" "}
              <a
                href="https://repository.arizona.edu/handle/10150/648661"
                target="_blank"
                rel="noreferrer"
                className="text-render-text underline hover:text-white"
              >
                A Grammar Sketch of Tutelo-Saponi
              </a>{" "}
              (2020). Corey supports the Woccon revitalization group, has taught its members how Woccon is pronounced and
              advises on how words are built.
            </p>
          </section>
          <section className="panel-card p-6">
            <p className="eyebrow">The Woccon revitalization group</p>
            <ul className="mt-3 space-y-1.5 text-[17px] text-render-text">
              {GROUP.map((name) => (
                <li key={name}>{name}</li>
              ))}
            </ul>
            <p className="mt-3 text-[15px] leading-relaxed text-render-muted">
              An independent, community-led effort, not an official program of any tribe. The group's sessions helped
              shape the words and sounds taught here.
            </p>
          </section>
          <section className="panel-card p-6">
            <p className="eyebrow">Technology</p>
            <h4 className="mt-2 font-display text-xl font-medium tracking-tight text-render-text">Austin Serio</h4>
            <p className="mt-2 text-[15px] leading-relaxed text-render-muted">
              Austin built this site, the Woccon chatbot on Messenger, and the tools that read the old sources and work
              out missing words. Austin also does some of the language work, guided by Rebecca.
            </p>
          </section>
        </div>
      </Section>

      <Section
        title="The speakers"
        about="We don't know the names of the Woccon speakers whose words Lawson wrote down. These speakers of Catawba shared the language with the people who recorded it. Two of its dialects lasted into their time: Esaw, the larger, and Saraw. Many other speakers were never named."
      >
        <div className="space-y-8">
          {SPEAKERS.map((g) => (
            <section key={g.dialect}>
              <h4 className="eyebrow">{g.dialect}</h4>
              <ul className="mt-3 grid gap-x-8 gap-y-5 sm:grid-cols-2">
                {g.people.map((s) => (
                  <li key={s.name}>
                    <p className="text-[17px] text-water-blue">{s.name}</p>
                    <p className="mt-0.5 text-sm leading-relaxed text-render-muted">{s.about}</p>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
        <p className="mt-6 max-w-2xl text-sm leading-relaxed text-render-subtle">
          Dialects as given by Blair Rudes (Catawba Phonemes, 2003, p. 221) and in Frank Siebert's notes.
        </p>
      </Section>

      <Section
        title={`Sources (${COUNT})`}
        about="We're grateful to everyone who recorded, studied and kept these words. Being listed here doesn't mean an author has endorsed this project."
      >
        <div className="border-b border-white/[0.08]">
          {SOURCE_GROUPS.map((g, i) => (
            <Fold key={g.title} title={`${g.title} (${g.sources.length})`} hint={g.about} open={i < 2}>
              <ul className="space-y-4">
                {g.sources.map((s) => (
                  <li key={`${s.who} ${s.year} ${s.title}`} className="max-w-3xl text-sm leading-relaxed">
                    <p className="text-render-muted">
                      {s.who}
                      {s.year && <span className="text-water-sky"> · {s.year}</span>}
                    </p>
                    <p className="text-[15px] text-render-text">
                      {s.href ? (
                        <a href={s.href} target="_blank" rel="noreferrer" className="underline hover:text-white">
                          {s.title}
                        </a>
                      ) : (
                        s.title
                      )}
                    </p>
                    {s.where && <p className="text-render-subtle">{s.where}</p>}
                  </li>
                ))}
              </ul>
            </Fold>
          ))}
        </div>
      </Section>
    </div>
  );
}
