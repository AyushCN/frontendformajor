"use client";
import { useState } from "react";
import {
  Folder,
  FileCode,
  GitBranch,
  Box,
  ChevronRight,
  Terminal,
  Globe,
  Code2,
} from "lucide-react";
import { Motion } from "./Actions";
import s from "./landing.module.css";
const views = [
  ["Workspace", Code2],
  ["Repository", GitBranch],
  ["Sandboxes", Box],
  ["Preview", Globe],
] as const;
export default function Showcase() {
  const [current, set] = useState("Workspace");
  return (
    <figure className={s.tour}>
      <div className={s.frame}>
        <div className={s.bar}>
          <Box size={18} />
          orders-api{" "}
          <span>
            <GitBranch size={14} />
            main
          </span>
          <b>Running</b>
        </div>
        <div className={s.tabs} role="group" aria-label="Example views">
          {views.map(([name, Icon]) => (
            <button
              key={name}
              aria-pressed={current === name}
              onClick={() => set(name)}
            >
              <Icon size={15} />
              {name}
            </button>
          ))}
        </div>
        <div className={s.panel} aria-live="polite" key={current}>
          {current === "Workspace" ? (
            <>
              <div className={s.editor}>
                <div>
                  <span>
                    <Folder size={15} />
                    src
                  </span>
                  <b>
                    <FileCode size={14} />
                    app.js
                  </b>
                  package.json
                  <br />
                  README.md
                </div>
                <div>
                  <small>
                    src <ChevronRight size={12} /> app.js
                  </small>
                  <pre>
                    <i>1</i>
                    <strong>import</strong> express <strong>from</strong>{" "}
                    <u>&quot;express&quot;</u>;<br />
                    <i>2</i>
                    <strong>const</strong> app = express();
                    <br />
                    <i>3</i>
                    <br />
                    <i>4</i>app.get(<u>&quot;/orders&quot;</u>, (req, res) =&gt;
                    &#123;
                    <br />
                    <i>5</i>
                    {"  "}res.json(&#123; orders: [] &#125;);
                    <br />
                    <i>6</i>&#125;);
                    <br />
                    <i>7</i>app.listen(process.env.PORT);
                  </pre>
                </div>
              </div>
              <div className={s.logs}>
                <b>
                  <Terminal size={16} /> Build logs
                </b>
                <span>✓</span> Container started
                <br />
                <span>✓</span> Preview available
                <i />
              </div>
            </>
          ) : current === "Repository" ? (
            <div className={s.list}>
              <h2>Connect a repository</h2>
              <div>
                Sandbox Name <span>orders-api</span>
              </div>
              <div>GitHub Repository URL</div>
              <code>https://github.com/example/orders-api</code>
              <div>
                Branch <span>main</span>
              </div>
            </div>
          ) : current === "Sandboxes" ? (
            <div className={s.list}>
              <h2>Cloud Sandboxes</h2>
              {[
                ["orders-api", "Running"],
                ["catalog", "Hibernated"],
                ["webhooks", "Building"],
              ].map(([name, state]) => (
                <div key={name}>
                  <Box size={17} />
                  {name}
                  <span>{state}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className={s.list}>
              <h2>Example API response</h2>
              <div>
                <strong>GET</strong> /orders <span>200 OK</span>
              </div>
              <pre>{'{\n  "orders": []\n}'}</pre>
            </div>
          )}
        </div>
      </div>
      <figcaption>
        Interactive example · Sample data <Motion />
      </figcaption>
    </figure>
  );
}
