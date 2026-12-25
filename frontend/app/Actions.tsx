"use client";
import { useRef, useState, useEffect } from "react";
import {
  ArrowRight,
  Menu,
  X,
  Copy,
  Pause,
  Play,
  GitBranch,
  Box,
  Hammer,
  Globe,
  KeyRound,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ThemeToggle } from "@/components/ThemeToggle";
import toast from "react-hot-toast";
import s from "./landing.module.css";

export function Start({ compact = false }: { compact?: boolean }) {
  const { isAuthenticated } = useAuth();
  return (
    <a
      className={compact ? s.small : s.primary}
      href={isAuthenticated ? "/dashboard" : "/api/auth/github"}
      onClick={() => {
        if (!isAuthenticated) localStorage.removeItem("asl_logged_out");
      }}
    >
      {!compact && !isAuthenticated && (
        <svg
          width="19"
          height="19"
          viewBox="0 0 16 16"
          fill="currentColor"
          aria-hidden="true"
        >
          <path d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z" />
        </svg>
      )}
      {isAuthenticated
        ? "Open dashboard"
        : compact
          ? "Get started"
          : "Get started with GitHub"}
      <ArrowRight size={16} />
    </a>
  );
}
export function Navigation({ children }: { children: React.ReactNode }) {
  const [open, set] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const { isAuthenticated } = useAuth();
  return (
    <header
      className={s.nav}
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          set(false);
          toggle.current?.focus();
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) set(false);
      }}
    >
      <div className={s.inner}>
        {children}
        <ThemeToggle className={s.theme} />
        <button
          ref={toggle}
          className={s.menu}
          aria-label={open ? "Close navigation" : "Open navigation"}
          aria-controls="navigation"
          aria-expanded={open}
          onClick={() => set(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav
          id="navigation"
          aria-label="Main"
          data-open={open}
          onClick={(e) => {
            if ((e.target as Element).closest("a")) set(false);
          }}
        >
          <div>
            {[
              ["product", "Product"],
              ["workflow", "How it works"],
              ["features", "Features"],
              ["architecture", "Architecture"],
            ].map(([id, name]) => (
              <a key={id} href={"#" + id}>
                {name}
              </a>
            ))}
          </div>
          <div>
            {!isAuthenticated && <a href="/login">Sign in</a>}
            <Start compact />
          </div>
        </nav>
      </div>
    </header>
  );
}
export function Share() {
  return (
    <button
      className={s.share}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(location.origin);
          toast.success("Platform link copied");
        } catch {
          toast.error("Could not copy link");
        }
      }}
    >
      <Copy size={15} />
      Copy site link
    </button>
  );
}

export function Motion() {
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    const page = document.getElementById("top")!;
    function update() {
      page.toggleAttribute("data-paused", paused || document.hidden);
    }
    update();
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, [paused]);
  const Icon = paused ? Play : Pause;
  return (
    <button
      type="button"
      className={s.motion}
      onClick={() => setPaused(!paused)}
      aria-label={paused ? "Play animations" : "Pause animations"}
      title={paused ? "Play animations" : "Pause animations"}
    >
      <Icon size={15} />
    </button>
  );
}
const steps = [
  [
    KeyRound,
    "Connect",
    "Sign in with GitHub to give API Sandbox Links access to your repositories.",
  ],
  [
    GitBranch,
    "Select",
    "Paste the repository URL and choose the branch you want to test.",
  ],
  [
    Box,
    "Create",
    "Name the sandbox, set environment variables and add a database if needed.",
  ],
  [
    Hammer,
    "Build",
    "Follow the logs as the project builds and starts in a separate Docker container.",
  ],
  [
    Globe,
    "Preview",
    "Once the app is available, open its preview link and test the API.",
  ],
] as const;
export function Workflow() {
  const [current, select] = useState(0);
  return (
    <ol
      className={s.steps}
      style={
        { "--progress": current / (steps.length - 1) } as React.CSSProperties
      }
    >
      {steps.map(([Icon, label, copy], index) => (
        <li key={label}>
          <button
            aria-pressed={current === index}
            onClick={() => select(index)}
          >
            <span>
              <Icon size={19} />
            </span>
            {label}
          </button>
          <p hidden={current !== index} aria-live="polite">
            <b>0{index + 1}</b>
            {copy}
          </p>
        </li>
      ))}
    </ol>
  );
}
