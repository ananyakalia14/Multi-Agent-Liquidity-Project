import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: "#14243A",
          deep: "#0D1929",
          muted: "#1E3350",
        },
        surface: "#FFFFFF",
        page: "#F5F7FA",
        ink: {
          DEFAULT: "#1E293B",
          muted: "#64748B",
        },
        border: {
          subtle: "#E3E8EF",
        },
        status: {
          success: "#16845B",
          warning: "#D4932B",
          danger: "#C54848",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
