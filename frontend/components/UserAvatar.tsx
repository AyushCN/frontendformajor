"use client";

import Link from "next/link";
import useSWR from "swr";
import { fetchWithAuth } from "@/lib/auth";
import { Avatar } from "./Avatar";

const fetcher = (url: string) => fetchWithAuth(url);

export function UserAvatar() {
  const { data: user } = useSWR<{ email?: string; username?: string; avatarUrl?: string; avatar_url?: string }>("/api/me", fetcher, {
    revalidateOnFocus: false,
  });

  const display = user?.username || user?.email;
  const avatar = user?.avatarUrl || user?.avatar_url;

  return (
    <Link
      href="/profile"
      className="w-8 h-8 rounded-full bg-primary-fixed/10 border border-primary-fixed/20 flex items-center justify-center text-primary-fixed hover:bg-primary-fixed/20 transition-colors overflow-hidden"
      title="Account"
    >
      <Avatar src={avatar} name={display} size="sm" />
    </Link>
  );
}
