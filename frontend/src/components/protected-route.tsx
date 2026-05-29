"use client";

import type { ReactNode } from "react";
import { useWedding } from "@/components/wedding-provider";
import { EmptyState, LoadingCard, PrimaryButton } from "@/components/ui";
import Link from "next/link";

/**
 * Wraps a page that requires authentication (a valid token).
 * Shows a login prompt when unauthenticated.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { token, loading } = useWedding();

  if (loading) {
    return <LoadingCard label="Checking authentication..." />;
  }

  if (!token) {
    return (
      <EmptyState
        title="Sign in to continue"
        description="You need to sign in before accessing this page. Go to settings to use dev login or paste a JWT."
        action={
          <Link href="/settings">
            <PrimaryButton type="button">Go to settings</PrimaryButton>
          </Link>
        }
      />
    );
  }

  return <>{children}</>;
}

/**
 * Wraps a page that requires both authentication and an active wedding.
 * Shows a prompt to create a wedding when none is selected.
 */
export function RequireWedding({ children }: { children: ReactNode }) {
  const { activeWedding, token, loading } = useWedding();

  if (loading) {
    return <LoadingCard label="Loading your wedding..." />;
  }

  if (!token) {
    return (
      <EmptyState
        title="Sign in to continue"
        description="You need to sign in before accessing this page. Go to settings to use dev login or paste a JWT."
        action={
          <Link href="/settings">
            <PrimaryButton type="button">Go to settings</PrimaryButton>
          </Link>
        }
      />
    );
  }

  if (!activeWedding) {
    return (
      <EmptyState
        title="Create your first wedding"
        description="Set up a wedding from Wedding Settings to unlock this feature."
        action={
          <Link href="/settings">
            <PrimaryButton type="button">Go to settings</PrimaryButton>
          </Link>
        }
      />
    );
  }

  return <>{children}</>;
}
