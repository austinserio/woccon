import { useState } from "react";
import { ChatWindow, Conversation, Message } from "../components/ChatWindow";
import { PageWater } from "../components/Water";

/** The Messenger bot on the web, open to anyone. The answers come from the same code (web_chat.py). */

const SAVED = "woccon_chat";
const WELCOME: Message = {
  from: "bot",
  text: "Welcome! I can help you learn about the Woccon language. Ask me about words, grammar, history or culture, or start a short lesson.",
  buttons: [
    { title: "How do you say dog?", text: "How do you say dog?" },
    { title: "About the language", text: "Tell me about the Woccon language and its history." },
    { title: "Vocabulary lesson", text: "I'd like to start a vocabulary lesson" },
    { title: "Grammar lesson", text: "I'd like to start a grammar lesson" },
  ],
};

const fresh = (): Conversation => ({ id: crypto.randomUUID(), messages: [WELCOME] });

/** Kept in this browser tab only, so a reload doesn't lose the conversation. */
function saved(): Conversation {
  try {
    const c = JSON.parse(sessionStorage.getItem(SAVED) || "");
    if (c.id && c.messages.length) return c;
  } catch {
    /* nothing saved, or it can't be read */
  }
  return fresh();
}

function keep(conversation: Conversation) {
  try {
    sessionStorage.setItem(SAVED, JSON.stringify(conversation));
  } catch {
    /* private browsing or full: the chat still works */
  }
}

export default function Chat() {
  const [asked, setAsked] = useState(0);
  return (
    <>
      {/* As on the review panel, the water rises from a third of the window to half as the work goes on. */}
      <PageWater level={1 / 3 + Math.min(asked, 6) / 36} />
      <ChatWindow
        title="Ask about Woccon"
        note="Words are checked against this site's records."
        first={saved}
        welcome={WELCOME}
        onChange={(c) => {
          keep(c);
          setAsked(c.messages.filter((m) => m.from === "you").length);
        }}
      />
    </>
  );
}
