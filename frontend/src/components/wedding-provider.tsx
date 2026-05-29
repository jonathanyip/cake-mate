"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, ApiError, clearAuthToken, getAuthToken, setAuthToken } from "@/lib/api";
import type { Wedding } from "@/lib/types";

const ACTIVE_WEDDING_KEY = "cakemate_active_wedding_id";

type WeddingContextValue = {
  weddings: Wedding[];
  activeWeddingId: number | null;
  activeWedding: Wedding | null;
  loading: boolean;
  error: string | null;
  token: string | null;
  setActiveWeddingId: (id: number) => void;
  refreshWeddings: () => Promise<void>;
  devLogin: () => Promise<void>;
  saveToken: (token: string) => void;
  logout: () => void;
};

const WeddingContext = createContext<WeddingContextValue | undefined>(undefined);

export function WeddingProvider({ children }: { children: React.ReactNode }) {
  const [weddings, setWeddings] = useState<Wedding[]>([]);
  const [activeWeddingId, setActiveWeddingIdState] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    const storedWeddingId = window.localStorage.getItem(ACTIVE_WEDDING_KEY);
    const storedToken = getAuthToken();
    setToken(storedToken);
    if (storedWeddingId) {
      setActiveWeddingIdState(Number(storedWeddingId));
    }
  }, []);

  const refreshWeddings = useCallback(async () => {
    setLoading(true);
    try {
      const weddingList = await api.weddings.list();
      setWeddings(weddingList);
      setError(null);
      setActiveWeddingIdState((currentId) => {
        const storedId = Number(window.localStorage.getItem(ACTIVE_WEDDING_KEY) ?? 0);
        const preferredId = currentId ?? (storedId || null);
        const nextId =
          preferredId && weddingList.some((wedding) => wedding.id === preferredId)
            ? preferredId
            : weddingList[0]?.id ?? null;

        if (nextId) {
          window.localStorage.setItem(ACTIVE_WEDDING_KEY, String(nextId));
        } else {
          window.localStorage.removeItem(ACTIVE_WEDDING_KEY);
        }

        return nextId;
      });
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.status === 401
            ? "Sign in from Wedding Settings to load your dashboard."
            : error.message
          : "Unable to load weddings.";
      setError(message);
      setWeddings([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshWeddings();
  }, [refreshWeddings, token]);

  const setActiveWeddingId = useCallback((id: number) => {
    setActiveWeddingIdState(id);
    window.localStorage.setItem(ACTIVE_WEDDING_KEY, String(id));
  }, []);

  const devLogin = useCallback(async () => {
    const response = await api.auth.devLogin();
    setAuthToken(response.access_token);
    setToken(response.access_token);
    await refreshWeddings();
  }, [refreshWeddings]);

  const saveToken = useCallback((nextToken: string) => {
    setAuthToken(nextToken);
    setToken(nextToken);
  }, []);

  const logout = useCallback(() => {
    clearAuthToken();
    setToken(null);
    setWeddings([]);
    setActiveWeddingIdState(null);
    window.localStorage.removeItem(ACTIVE_WEDDING_KEY);
  }, []);

  const value = useMemo<WeddingContextValue>(() => {
    const activeWedding = weddings.find((wedding) => wedding.id === activeWeddingId) ?? null;
    return {
      weddings,
      activeWeddingId,
      activeWedding,
      loading,
      error,
      token,
      setActiveWeddingId,
      refreshWeddings,
      devLogin,
      saveToken,
      logout,
    };
  }, [activeWeddingId, devLogin, error, loading, logout, refreshWeddings, saveToken, setActiveWeddingId, token, weddings]);

  return <WeddingContext.Provider value={value}>{children}</WeddingContext.Provider>;
}

export function useWedding() {
  const context = useContext(WeddingContext);
  if (!context) {
    throw new Error("useWedding must be used inside WeddingProvider");
  }
  return context;
}
