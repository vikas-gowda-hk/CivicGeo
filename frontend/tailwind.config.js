/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "system-ui", "Segoe UI", "Roboto", "sans-serif"], display: ["'Plus Jakarta Sans'", "Inter", "sans-serif"] },
      colors: {
        brand: { 50: "#eefbf7", 100: "#d5f5ea", 200: "#aeead8", 300: "#78d8c0", 400: "#41bea3", 500: "#1fa38a", 600: "#128371", 700: "#11695c", 800: "#12544b", 900: "#11453f", 950: "#062724" },
        ink: { 900: "#0f1f2e", 700: "#33465a", 500: "#64748b" },
        saffron: { 400: "#f5b335", 500: "#ec9a0b" },
      },
      boxShadow: { card: "0 1px 2px rgba(15,31,46,.06), 0 4px 16px rgba(15,31,46,.06)" },
    },
  },
  plugins: [],
};
