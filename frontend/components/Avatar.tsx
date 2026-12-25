"use client";

import { useState } from "react";
import { User } from "lucide-react";

type AvatarProps = { src?: string; name?: string; size?: "sm" | "md" | "lg"; className?: string };

export function Avatar({ src, name, size = "md", className = "" }: AvatarProps) {
  const [failedSrc, setFailedSrc] = useState<string>();
  const dimensions = size === "lg" ? "w-16 h-16 text-lg" : size === "sm" ? "w-8 h-8 text-xs" : "w-9 h-9 text-sm";
  return (
    <span className={`inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-primary-fixed/10 text-primary-fixed ${dimensions} ${className}`}>
      {src && src !== failedSrc ? <img src={src} alt={name ? `${name} avatar` : "Profile avatar"} className="h-full w-full object-cover" referrerPolicy="no-referrer" onError={() => setFailedSrc(src)} /> : name ? name.slice(0, 2).toUpperCase() : <User className="h-1/2 w-1/2" />}
    </span>
  );
}
