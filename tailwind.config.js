/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        canvas: "#0b0e14",
        surface: "#11161f",
        elevated: "#161c28",
        border: "#232c3d",
        accent: {
          DEFAULT: "#4f7cff",
          hover: "#638dff",
          muted: "rgba(79, 124, 255, 0.14)",
        },
        crit: "#ef4444",
        high: "#f97316",
        med: "#eab308",
        low: "#38bdf8",
        ok: "#22c55e",
      },
      fontFamily: {
        sans: [
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};
