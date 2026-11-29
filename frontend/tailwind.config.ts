import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  darkMode: "media", // follows the macOS light/dark setting
  theme: { extend: {} },
  plugins: [],
};
export default config;
