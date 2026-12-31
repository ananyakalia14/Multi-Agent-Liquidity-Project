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
          DEFAULT: "#5B2D90",
          dark: "#4A2378",
          hover: "#4F2680",
          light: "#7C4DBA",
          soft: "#F5F1FA",
          border: "#DFD3EE",
        },
        navy: {
          DEFAULT: "#5B2D90",
          deep: "#3B1B61",
          muted: "#F5F1FA",
        },
        surface: {
          DEFAULT: "#FFFFFF",
          subtle: "#F9FAFB",
          header: "#FCFCFD",
        },
        page: "#F7F8FA",
        ink: {
          DEFAULT: "#101828",
          secondary: "#344054",
          muted: "#667085",
          faint: "#98A2B3",
        },
        border: {
          subtle: "#E4E7EC",
          strong: "#D0D5DD",
        },
        support: {
          slate: "#667085",
          green: "#067647",
          greenSoft: "#ECFDF3",
          blue: "#1D4ED8",
          blueSoft: "#EFF6FF",
        },
        status: {
          success: "#067647",
          warning: "#B54708",
          danger: "#B42318",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "Inter", "system-ui", "-apple-system", "sans-serif"],
      },
      boxShadow: {
        soft: "0 1px 2px rgba(16, 24, 40, 0.05)",
        card: "0 1px 3px rgba(16, 24, 40, 0.06), 0 1px 2px rgba(16, 24, 40, 0.04)",
        lift: "0 4px 12px rgba(16, 24, 40, 0.08)",
        pill: "0 1px 2px rgba(91, 45, 144, 0.18)",
      },
    },
  },
  plugins: [],
};

export default config;
