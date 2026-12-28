import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#844FC1",
          dark: "#6B3AA6",
          light: "#A478D6",
          soft: "#F3ECFA",
        },
        navy: {
          DEFAULT: "#844FC1",
          deep: "#6B3AA6",
          muted: "#F3ECFA",
        },
        surface: "#FFFFFF",
        page: "#F8F9FA",
        ink: {
          DEFAULT: "#2E334D",
          muted: "#6C7293",
        },
        border: {
          subtle: "#E8E6F2",
        },
        support: {
          slate: "#6C7293",
          green: "#21BF06",
          greenSoft: "#ECFAEA",
          blue: "#3B86D1",
          blueSoft: "#ECF4FC",
        },
        status: {
          success: "#21BF06",
          warning: "#F59E0B",
          danger: "#E84C61",
        },
      },
      fontFamily: {
        sans: ["var(--font-nunito)", "Nunito", "system-ui", "-apple-system", "sans-serif"],
      },
      boxShadow: {
        soft: "0 4px 20px rgba(132, 79, 193, 0.06)",
        lift: "0 10px 30px rgba(132, 79, 193, 0.13)",
        pill: "0 4px 14px rgba(132, 79, 193, 0.25)",
      },
    },
  },
  plugins: [],
};

export default config;
