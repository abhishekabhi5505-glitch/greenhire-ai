"use client";
import useSWR, { mutate } from "swr";
import { ApiError, fetcher, send } from "@/lib/api";
import type { User } from "@/lib/types";

export function useUser() {
  const { data, error, isLoading, mutate } = useSWR<User>("/auth/me", fetcher, { shouldRetryOnError: false, revalidateOnFocus: false });
  const unauthenticated = error instanceof ApiError && error.status === 401;
  return { user: data, isLoading, unauthenticated, error: unauthenticated ? undefined : error, mutate };
}

export async function logout() {
  await send("/auth/logout", "POST");
  await mutate("/auth/me", undefined, { revalidate: false });
  window.location.href = "/login";
}
