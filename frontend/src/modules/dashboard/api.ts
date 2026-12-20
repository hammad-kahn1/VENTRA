"use client";

import { useQuery } from "@tanstack/react-query";

import { mockResponse } from "@/lib/api";

import { demoDashboard, emptyDashboard } from "./data";
import type { DashboardData } from "./types";

export const dashboardKeys = {
  all: ["dashboard"] as const,
  overview: () => [...dashboardKeys.all, "overview"] as const,
};

export function useDashboardOverview() {
  return useQuery<DashboardData>({
    queryKey: dashboardKeys.overview(),
    // Swapped for apiFetch("/reports/...") once the reporting endpoints are connected.
    queryFn: () => mockResponse(demoDashboard, emptyDashboard),
  });
}
