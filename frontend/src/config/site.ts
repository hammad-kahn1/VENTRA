export const siteConfig = {
  name: "VENTRA",
  tagline: "Enterprise, Simplified.",
  description:
    "VENTRA is an enterprise resource planning suite for sales, purchasing, inventory, finance and people.",
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
} as const;
