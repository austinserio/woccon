import { FormEvent, Fragment, ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

/** One conversation with the bot: the Chat page, or a question about one entry (AskAbout). The server side is web_chat.py. */

export type About = { kind: "word" | "rule" | "match" | "sound"; id: string };
type Button = { title: string; text: string };
export type Message = { from: "you" | "bot"; text: string; buttons?: Button[]; audio?: string | null; dictionary?: boolean };
export type Conversation = { id: string; messages: Message[] };

const MAX_LETTERS = 1000;

async function ask(conversation: string, text: string, about?: About): Promise<Message[]> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ conversation, text, about }),
  }).catch(() => null);
  const body = await res?.json().catch(() => null);
  if (!res?.ok || !body?.messages?.length) {
    throw new Error(typeof body?.detail === "string" ? body.detail : "I couldn't be reached. Please try again in a minute.");
  }
  return body.messages.map((m: Omit<Message, "from">, i: number) => ({ ...m, from: "bot", dictionary: i === 0 && body.from_dictionary }));
}

/** The bot marks bold with **stars**; everything else is shown as plain text. */
function Text({ children }: { children: string }) {
  return (
    <p className="chat-text">
      {children.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>))}
    </p>
  );
}

function Listen({ src }: { src: string }) {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [state, setState] = useState<"ready" | "playing" | "failed">("ready");
  useEffect(() => () => audio.current?.pause(), []);
  const play = () => {
    const clip = (audio.current ??= new Audio(src));
    clip.onended = () => setState("ready");
    clip.onerror = () => setState("failed");
    setState("playing");
    clip.play().catch(() => setState("failed"));
  };
  if (state === "failed") return <p className="chat-status">The recording couldn't be played.</p>;
  return (
    <button type="button" className="chat-chip self-start" onClick={play} disabled={state === "playing"}>
      {state === "playing" ? "Playing…" : "Listen"}
    </button>
  );
}

export function ChatWindow({
  title,
  note,
  first,
  welcome,
  about,
  placeholder = "Type a question",
  onChange,
  onClose,
}: {
  title: ReactNode;
  note: string;
  first: () => Conversation;
  /** What "Start over" goes back to. */
  welcome: Message;
  about?: About;
  placeholder?: string;
  onChange?: (conversation: Conversation) => void;
  onClose?: () => void;
}) {
  const [{ id, messages }, setConversation] = useState(first);
  const [draft, setDraft] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [problem, setProblem] = useState<{ why: string; text: string } | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const Title = onClose ? "h2" : "h1";
  const current = useRef(id);
  current.current = id;

  useEffect(() => {
    onChange?.({ id, messages });
  }, [id, messages]);

  useEffect(() => {
    if (messages.length > 1 || waiting) log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages, waiting, problem]);

  useEffect(() => {
    const box = input.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight + 2, 120)}px`;
  }, [draft]);

  const add = (more: Message[]) => setConversation((c) => ({ ...c, messages: [...c.messages, ...more] }));

  const send = async (raw: string, again = false) => {
    const text = raw.trim();
    if (!text || waiting) return;
    if (!again) add([{ from: "you", text }]);
    setProblem(null);
    setWaiting(true);
    try {
      const answer = await ask(id, text, about);
      if (current.current === id) add(answer);
    } catch (e) {
      if (current.current === id) setProblem({ why: (e as Error).message, text });
    } finally {
      if (current.current === id) setWaiting(false);
    }
  };

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (waiting || !draft.trim()) return;
    void send(draft);
    setDraft("");
    input.current?.focus();
  };

  const startOver = () => {
    setConversation({ id: crypto.randomUUID(), messages: [welcome] });
    setProblem(null);
    setWaiting(false);
    setDraft("");
    input.current?.focus();
  };

  const choices = waiting || problem ? [] : messages[messages.length - 1].buttons ?? [];

  return (
    <section className="chat-panel" aria-labelledby="chat-title">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <Title id="chat-title" className="chat-title">{title}</Title>
          <p className="chat-status">{note}</p>
        </div>
        <div className="-mr-3 -mt-1 flex shrink-0">
          {messages.length > 1 && (
            <button type="button" className="btn-ghost min-h-[44px]" onClick={startOver}>
              Start over
            </button>
          )}
          {onClose && (
            <button type="button" className="btn-ghost min-h-[44px]" onClick={onClose}>
              Close
            </button>
          )}
        </div>
      </div>

      <div ref={log} className="chat-log" role="log" aria-live="polite" aria-label="Conversation" tabIndex={0}>
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg ${m.from === "you" ? "chat-msg-you" : "chat-msg-us"} ${m.dictionary ? "chat-msg-word" : ""}`}>
            <span className="sr-only">{m.from === "you" ? "You said:" : "Answer:"}</span>
            {m.dictionary && <span className="chat-msg-label">From the dictionary</span>}
            {m.text && <Text>{m.text}</Text>}
            {m.audio && <Listen src={m.audio} />}
          </div>
        ))}
        {waiting && <p className="chat-status">Looking it up…</p>}
        {problem && (
          <div className="flex flex-wrap items-center gap-3" role="alert">
            <p className="chat-status">{problem.why}</p>
            <button type="button" className="chat-chip" onClick={() => void send(problem.text, true)}>
              Try again
            </button>
          </div>
        )}
      </div>

      <div className="chat-foot">
        {choices.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {choices.map((b) => (
              <button key={b.title} type="button" className="chat-chip" onClick={() => void send(b.text)}>
                {b.title}
              </button>
            ))}
          </div>
        )}
        <form className="flex items-end gap-3" onSubmit={submit}>
          <textarea
            ref={input}
            className="chat-input"
            rows={1}
            maxLength={MAX_LETTERS}
            value={draft}
            placeholder={placeholder}
            aria-label="Your message"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button type="submit" className="btn-primary min-h-[44px] px-6 text-[15px]" disabled={waiting || !draft.trim()}>
            Send
          </button>
        </form>
        <p className="chat-hint">
          It can make mistakes, so check words in the <Link to="/dictionary">Dictionary</Link>. Please don't share personal
          information. <Link to="/privacy">Privacy</Link>
        </p>
      </div>
    </section>
  );
}
