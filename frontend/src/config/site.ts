export const siteConfig = {
  name: "VENTRA",
  tagline: "Enterprise, Simplified.",
  description:
    "VENTRA is an enterprise resource planning suite for sales, purchasing, inventory, finance and people.",
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
  /** When true, data hooks use the bundled demo data instead of the API. */
  useMockApi: (process.env.NEXT_PUBLIC_USE_MOCK_API ?? "true") === "true",
} as const;
