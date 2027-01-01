/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      // Noto Sans has every letter the sources use (ʔ ə ɛ ᶦ ᴷ and stacked marks). Outfit and DM Mono don't, so they are
      // only for English: Outfit for titles and buttons, DM Mono for labels and numbers. See docs/PANEL_DESIGN.md.
      fontFamily: {
        sans: ["Noto Sans", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["Outfit", "Noto Sans", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["DM Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        render: {
          canvas: "#050b10",
          surface: "#0a1621",
          elevated: "#0f2030",
          border: "#1c3347",
          "border-hover": "#2d5069",
          muted: "#a3b5c4",
          subtle: "#8499ab",
          text: "#f0f6fa",
          accent: "#3fbfa7",
        },
        // The wave on the MMIP review panel, surface to deep. Brighter is more important.
        water: {
          mint: "#7bedd8",
          teal: "#3fbfa7",
          ice: "#bfe4f7",
          sky: "#6cc0ee",
          blue: "#82aaff",
          tide: "#1b6f9a",
          deep: "#1f7fae",
          abyss: "#0b2f57",
          ink: "#04141c",
        },
        // Whose word it is, everywhere.
        woccon: "#7bedd8",
        community: "#6cc0ee",
        catawba: "#82aaff",
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.4), 0 4px 12px rgba(0,0,0,0.25)",
        "card-hover": "0 4px 16px rgba(0,0,0,0.45), 0 0 0 1px rgba(255,255,255,0.06)",
        glow: "0 0 20px rgba(255,255,255,0.08)",
      },
      animation: {
        "fade-in": "fadeIn 0.35s ease-out",
        "slide-up": "slideUp 0.4s ease-out",
        "pulse-soft": "pulseSoft 2s ease-in-out infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        slideUp: {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        pulseSoft: {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.7" },
        },
      },
      transitionDuration: {
        DEFAULT: "200ms",
      },
    },
  },
  plugins: [],
};
