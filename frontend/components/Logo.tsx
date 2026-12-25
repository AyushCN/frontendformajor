import { MountainSnow } from "lucide-react";
import Link from "next/link";

type LogoProps = {
  href?: string;
  showName?: boolean;
  className?: string;
  imageClassName?: string;
};

export function Logo({ href, showName = true, className = "", imageClassName = "" }: LogoProps) {
  const content = (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <MountainSnow size={31} strokeWidth={2.2} aria-hidden="true" className={`shrink-0 text-primary ${imageClassName}`} />
      {showName && <span className="font-bold tracking-tight text-on-surface">API Sandbox Links</span>}
    </span>
  );
  return href ? <Link href={href} aria-label="API Sandbox Links home">{content}</Link> : content;
}
