"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";

interface AuthContextType {
  isAuthenticated: boolean;
  login: () => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Instead of storing the token, we just track if the user is authenticated
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    const isExplicitlyLoggedOut =
      typeof window !== "undefined" &&
      localStorage.getItem("asl_logged_out") === "1";

    // Check if the backend recognizes our session by hitting /api/me
    fetchWithAuth("/api/me", { cache: "no-store" })
      .then(() => {
        if (isExplicitlyLoggedOut) {
          setIsAuthenticated(false);
          if (
            pathname !== "/" &&
            pathname !== "/login" && 
            pathname !== "/register" &&
            pathname !== "/forgot-password" &&
            pathname !== "/reset-password" &&
            pathname !== "/verify"
          ) {
            router.push("/login");
          }
          return;
        }

        setIsAuthenticated(true);
        if (
          pathname === "/login" || 
          pathname === "/register" ||
          pathname === "/forgot-password" ||
          pathname === "/reset-password" ||
          pathname === "/verify"
        ) {
          router.push("/dashboard");
        }
      })
      .catch(() => {
        setIsAuthenticated(false);
        if (
          pathname !== "/" &&
          pathname !== "/login" && 
          pathname !== "/register" &&
          pathname !== "/forgot-password" &&
          pathname !== "/reset-password" &&
          pathname !== "/verify"
        ) {
          router.push("/login");
        }
      });
  }, [pathname, router]);

  const login = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("asl_logged_out");
    }
    setIsAuthenticated(true);
    router.push("/dashboard");
  };

  const logout = async () => {
    if (typeof window !== "undefined") {
      localStorage.setItem("asl_logged_out", "1");
    }
    try {
      await fetchWithAuth("/api/auth/logout", { method: "POST" });
    } catch (e) {
      // Ignore
    }
    setIsAuthenticated(false);
    router.push("/login");
  };

  return (
    <AuthContext.Provider value={{ isAuthenticated, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

export const fetchWithAuth = async (url: string, options: RequestInit = {}) => {
  // Always include credentials so the browser sends the HttpOnly cookie
  const res = await fetch(url, { ...options, credentials: "include" });
  
  if (res.status === 401) {
    if (typeof window !== "undefined") {
      const publicPaths = ["/login", "/register", "/forgot-password", "/reset-password", "/verify", "/"];
      if (!publicPaths.includes(window.location.pathname)) {
        window.location.href = "/login";
      }
    }
    throw new Error("Unauthorized");
  }
  
  if (!res.ok) {
    let errorMsg = "An error occurred";
    try {
      const data = await res.json();
      errorMsg = data.error || data.message || (typeof data === "string" ? data : JSON.stringify(data));
    } catch {
      try {
        const text = await res.text();
        if (text) errorMsg = text;
      } catch {
        // ignore
      }
    }
    throw new Error(errorMsg);
  }
  
  return res.json();
};
