import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { track } from "../analytics";
import { About, ChatWindow, Message } from "./ChatWindow";

/** The first questions offered, for someone who doesn't know what to ask. */
const STARTERS: Record<About["kind"], string[]> = {
  word: ["How do we know this word?", "How do I say it?"],
  rule: ["Explain this simply", "Give me an example", "How do we know this?"],
  match: ["Explain this simply", "How sure is this?"],
  sound: ["Explain this simply", "Which words show it?", "How sure is this?"],
};

/** "Ask about this" on an entry: the chat, in a window over the page. The server looks the entry up itself (entry_chat.py). */
export function AskAbout({ kind, id, title }: About & { title: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={`Ask about this: ${title}`}
        className="btn-ghost"
        onClick={() => {
          track("change_view", "ask_about", kind);
          setOpen(true);
        }}
      >
        Ask about this
      </button>
      {open && createPortal(<AskWindow about={{ kind, id }} title={title} onClose={() => setOpen(false)} />, document.body)}
    </>
  );
}

function AskWindow({ about, title, onClose }: { about: About; title: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal(); // keeps the keyboard inside, and closing goes back to the button
    document.documentElement.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = "";
    };
  }, []);
  const welcome: Message = {
    from: "bot",
    text: "What would you like to know about this? Pick a question or type your own.",
    buttons: STARTERS[about.kind].map((q) => ({ title: q, text: q })),
  };
  return (
    <dialog
      ref={dialog}
      className="ask-window"
      aria-labelledby="chat-title"
      onClose={onClose}
      onClick={(e) => {
        const outside = e.target === e.currentTarget;
        if (outside || (e.target as Element).closest("a")) dialog.current?.close();
      }}
    >
      <ChatWindow
        title={title}
        note="Answers use this site's records."
        first={() => ({ id: crypto.randomUUID(), messages: [welcome] })}
        welcome={welcome}
        about={about}
        placeholder="Ask about this"
        onClose={() => dialog.current?.close()}
      />
    </dialog>
  );
}
