import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./features/**/*.{js,ts,jsx,tsx,mdx}",
    "./hooks/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: "#0B0D11",
          900: "#11141B",
          850: "#161A23",
          800: "#1D222E",
          700: "#2A3142",
        },
        gold: {
          300: "#E6C775",
          400: "#D4AF55",
          500: "#C29B3F",
          600: "#9E7C2E",
        },
      },
    },
  },
  plugins: [],
};

export default config;
