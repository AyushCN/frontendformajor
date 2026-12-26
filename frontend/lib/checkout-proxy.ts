import type { NextRequest } from "next/server";

type CheckoutOperation =
  | "file" | "files" | "files/delete"
  | "git/branch" | "git/branches" | "git/checkout" | "git/log"
  | "git/status" | "git/untrack" | "git/pull";

// The Go API owns checkout resolution, permissions, locking and mutations.
// Never retry a denial or redirect a credentialed request to another origin.
export function checkoutProxy(operation: CheckoutOperation) {
  return async (request: NextRequest, context: { params: Promise<{ id: string }> }) => {
    const { id } = await context.params;
    if (!/^[a-zA-Z0-9_-]+$/.test(id)) {
      return Response.json({ error: "Invalid sandbox identifier" }, { status: 400 });
    }
    const headers = new Headers();
    for (const name of ["cookie", "authorization", "content-type"]) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    try {
      const base = process.env.BACKEND_URL || "http://localhost:8080";
      const url = new URL(`/api/sandboxes/${id}/${operation}`, base);
      if (operation === "file" && request.method === "GET") {
        url.searchParams.set("path", request.nextUrl.searchParams.get("path") ?? "");
      }
      const upstream = await fetch(url, {
        method: request.method,
        headers,
        body: request.method === "GET" ? undefined : await request.text(),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(30_000),
      });
      const out = new Headers({ "cache-control": "private, no-store" });
      for (const name of ["content-type", "x-cow-forked-sandbox-id", "x-cow-forked-subdomain"]) {
        const value = upstream.headers.get(name);
        if (value) out.set(name, value);
      }
      return new Response(upstream.body, { status: upstream.status, headers: out });
    } catch (err) {
      const timeout = err instanceof Error && err.name === "TimeoutError";
      return Response.json({ error: "Checkout service unavailable" }, { status: timeout ? 504 : 502 });
    }
  };
}
