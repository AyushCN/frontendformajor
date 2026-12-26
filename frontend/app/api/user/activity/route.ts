import { NextRequest, NextResponse } from "next/server";

export interface AuditLog {
  id: string;
  action: string;
  resource: string;
  timestamp: string;
}

export async function GET(req: NextRequest) {
  const activities: AuditLog[] = [];
  const seen = new Set<string>();

  const backend = process.env.BACKEND_URL || "http://localhost:8080";
  const cookie = req.headers.get("cookie") || "";
  const authHeader = req.headers.get("authorization") || "";
  const headers: Record<string, string> = {
    ...(cookie ? { cookie } : {}),
    ...(authHeader ? { authorization: authHeader } : {}),
  };

  const addActivity = (item: AuditLog) => {
    if (!item.id || seen.has(item.id)) return;
    seen.add(item.id);
    activities.push(item);
  };

  try {
    const [projRes, sbRes] = await Promise.all([
      fetch(`${backend}/api/projects`, { headers, cache: "no-store" }),
      fetch(`${backend}/api/sandboxes`, { headers, cache: "no-store" }),
    ]);

    if (projRes.ok) {
      const pData = await projRes.json();
      const projects: any[] = Array.isArray(pData) ? pData : pData?.projects || [];

      const projectActivityCalls = projects.map(async (p) => {
        if (p.createdAt || p.created_at) {
          addActivity({
            id: `proj-created-${p.id}`,
            action: "PROJECT_CREATED",
            resource: p.name || p.id,
            timestamp: p.createdAt || p.created_at,
          });
        }
        try {
          const actRes = await fetch(`${backend}/api/projects/${p.id}/activity`, {
            headers,
            cache: "no-store",
          });
          if (actRes.ok) {
            const events = await actRes.json();
            if (Array.isArray(events)) {
              for (const ev of events) {
                addActivity({
                  id: `audit-${ev.id}`,
                  action: ev.action || "PROJECT_EVENT",
                  resource: ev.resource || p.name || "",
                  timestamp: ev.createdAt || ev.created_at || new Date().toISOString(),
                });
              }
            }
          }
        } catch {
          // ignore per-project activity fetch failure
        }
      });

      await Promise.all(projectActivityCalls);
    }

    if (sbRes.ok) {
      const sData = await sbRes.json();
      const sandboxes: any[] = Array.isArray(sData) ? sData : sData?.sandboxes || [];
      for (const sb of sandboxes) {
        if (sb.created_at || sb.createdAt) {
          addActivity({
            id: `sb-created-${sb.id}`,
            action: "SANDBOX_CREATED",
            resource: `${sb.name || sb.subdomain || sb.id} (${sb.branch || "main"})`,
            timestamp: sb.created_at || sb.createdAt,
          });
        }
      }
    }
  } catch {
    // Return whatever real activities were gathered
  }

  activities.sort(
    (a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime(),
  );

  return NextResponse.json(activities);
}
