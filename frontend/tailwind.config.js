/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0d1117",
        panel: "#161b22",
        panel2: "#1c2330",
        line: "#2a3340",
        mute: "#8b98a9",
        acc: "#4f8cff",
        ok: "#3fb950",
        hi: "#f85149",
        med: "#d29922",
        low: "#58a6ff",
      },
    },
  },
  plugins: [],
};
