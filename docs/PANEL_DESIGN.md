# How the control panel looks

Tokens are in `panel/tailwind.config.js`, shared classes in `panel/src/index.css`, shared pieces in
`panel/src/components/ui.tsx`. Use those before writing new styles.

## Rules

- **Word forms are always Noto Sans.** Outfit and DM Mono have no ʔ, ə or ɛ, so they are only for English: Outfit
  (`font-display`) for titles and buttons, DM Mono (`font-mono`, `.eyebrow`) for small labels and counts. Fonts are
  bundled with the panel, not loaded from another site.
- **The word comes first.** Largest: the form. Then its meaning. Then what a person has to do. Sources are small and
  grey, but every one can be opened.
- **Colour is the wave from the MMIP review panel** (`water` in the Tailwind config): mint, teal, sky, blue, then deep and
  abyss. Blues and blue-greens only. No yellow, orange, green or purple; red appears only when something failed.
- **Depth is the hierarchy.** Brighter is nearer the surface and matters more. Page: near black. Card: a tint of abyss.
  The one thing a page is about: a `.hero` panel, with `<Water />` along its foot, text above it. The water moves like the review
  panel's, and holds still for anyone who has asked their device for less motion. Main button: teal.
  Low confidence is deep blue and rises to mint.
- **Word lists are tiles**, two across on a wide screen (`.word-grid`), under a `.hero` naming the language. In review the
  top edge of the tile (`.word-top`) says whose word it is, and the water rises as the pile goes down.
- **Every page opens on `Hero`**, except Chat and Privacy (`components/ui.tsx`): its title, count, one line about it, and its search.
- **Longer reading sits on `.glass`** (for and against), over a soft glow.
- **Each shade has a job.** Whose word: `woccon` mint, `community` sky, `catawba` blue. Status: teal settled, sky needs a
  look, solid sky is a problem to fix. Answers: Agree teal, Disagree blue, Unsure sky. The words always say it too.
- **Three layers:** page, `.panel-card`, `.tile` for something you open. Long evidence folds behind a row that says what
  is inside.
- **`TabStrip` switches views of a page, `PillTabs` filters or picks inside one.** The tabs sit in one
  rounded rail with the open one filled `tide`; the pills under it are black and white, so the two levels never look alike. Pill rows
  start at the same left edge as the text above.
- **Buttons have words**, not only an icon. The one exception is the (i) that says what a step does (`StepTip`), on dark frosted glass (`.glass-tip`). It opens on hover, focus or a tap.

## Browse and To review

A menu link opens the page on Browse, in Woccon. `To review` is one list for both languages, headed by language, with an
All / Woccon / Catawba filter. A count always says which languages it adds up. The address holds the state:
`?lang=catawba`, `?doc=`, `?review=1&lang=`.

## Chat

The whole-page wave (`PageWater`, the review panel's own numbers) moves behind one dark frosted panel (`.chat-panel`), centred, 760px
wide at most, that fills the height; on phones and tablets a thin edge of water is left round it. Beside the side menu the water rises
from a third of the window to half over the first six questions. It runs on under the side menu, which is the same glass (`.glass-nav`).
An answer straight from the dictionary is labelled, and its Woccon word
is mint. The top and the box you type in stay put and the conversation scrolls. Answers are sky bubbles on the left, the visitor's are
pale on the right. Choices sit above the box, as pills, and only for the latest answer.

"Ask about this" on a dictionary word, a rule or a Comparative card opens the same panel as a window over the page (`.ask-window`, 640px
wide at most), headed with the entry in Noto Sans because it can be a word form. Closing it goes back to the same place.

## Phones

On phones and tablets the top bar is plain while the menu is closed: no wave, no line under it, and its last 16px fade into the page. Once
the menu is open the wave runs under the bar and the menu together (`PhoneMenuWater`), which are clearer glass than the rest (45% black).
It stays inside them: page text never sits on water, and the page's own words don't show through. On the chat page, whose own wave fills
the page, the waterline rests below the closed bar so the bar never cuts through the crests.

The sign-in screens (`SignInPage`: sign in, forgot password, new password, invitation) have the wave over the whole window, half full, with
the form on a glass card (`.sign-in-card`).

Every page has to work at 360px wide with no sideways page scroll. Below 1024px the side menu becomes a Menu button (its links are
centred both ways, and a list too long for the screen starts at the top and scrolls), and
side lists become dropdowns. Wide tables scroll inside their own card. Touch targets are 44px, and fields use 16px text
so iPhones don't zoom in.
