import s from "./landing.module.css";

// Keep the groups aligned with backend/internal/orchestrator/language_adapter.go,
// sidecar_database.go and builder_resolver.go. Detection is not a build guarantee.
const tracks = [
  [
    [
      "Language adapters",
      "Python",
      "Node.js",
      "Go",
      "Java",
      "Rust",
      "C",
      "C++",
    ],
    [
      "Framework detection",
      "FastAPI",
      "Express",
      "Django",
      "Next.js",
      "Flask",
      "Fastify",
      "Koa",
      "Tornado",
      "aiohttp",
      "Streamlit",
      "Gradio",
      "Bottle",
      "Uvicorn",
    ],
    ["Source detection", "JavaScript", "TypeScript"],
  ],
  [
    ["Database options", "PostgreSQL 16", "MySQL 8"],
    ["Builders", "Railpack", "Dockerfile", "Nixpacks (opt-in)"],
    [
      "Platform",
      "GitHub",
      "Docker Engine",
      "BuildKit",
      "Redis",
      "Traefik",
      "WebSockets",
      "Git",
    ],
  ],
] as const;

export default function TechnologyBands() {
  return (
    <section className={s.bands} aria-label="Technology and integrations">
      {tracks.map((groups) => (
        <div className={s.ribbon} key={groups[0][0]}>
          <div className={s.track}>
            {[0, 1].map((copy) => (
              <div key={copy} aria-hidden={copy === 1} className={s.cycle}>
                {groups.map(([title, ...names]) => (
                  <div key={title} className={s.group}>
                    <b>{title}</b>
                    {names.map((name) => (
                      <span key={name}>{name}</span>
                    ))}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      ))}
    </section>
  );
}
