"use client";

import * as React from "react";

import { AccessDenied } from "./access-denied";
import { useAuth } from "./auth-provider";

/**
 * Renders children only when the account holds any of the permissions.
 * This is a convenience for the interface; the API enforces every permission itself.
 */
export function RequirePermission({
  any,
  children,
  fallback,
}: {
  any: string[];
  children: React.ReactNode;
  /** Defaults to an access-denied card; pass null to render nothing. */
  fallback?: React.ReactNode;
}) {
  const { can } = useAuth();
  if (can(...any)) return children;
  return fallback === undefined ? <AccessDenied /> : fallback;
}
