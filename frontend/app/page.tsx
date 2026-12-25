import { Logo } from "@/components/Logo";
import type { Metadata } from "next";
import {
  ArrowDown,
  ArrowRight,
  Box,
  Database,
  GitBranch,
  Clock,
  Radio,
  Globe,
  Layers,
} from "lucide-react";
import { Navigation, Start, Share, Workflow } from "./Actions";
import Landscape from "./Landscape";
import Showcase from "./Showcase";
import TechnologyBands from "./TechnologyBands";
import s from "./landing.module.css";

const title = "API Sandbox Links | Self-hosted sandboxes for GitHub branches";
const description =
  "Build a GitHub branch in its own Docker container. Edit code, follow logs and share an API preview on infrastructure you control.";
export const metadata: Metadata = {
  title,
  description,
  openGraph: { title, description, type: "website" },
};
function Brand() {
  return (
    <Logo href="#top" className={s.brand} />
  );
}
export default function LandingPage() {
  return (
    <div id="top" className={s.page}>
      <a className={s.skip} href="#main">
        Skip to content
      </a>
      <Navigation>
        <Brand />
      </Navigation>
      <main id="main">
        <section className={s.hero}>
          <div className={s.inner}>
            <div className={s.head}>
              <div className={s.kicker}>
                <GitBranch size={16} />
                Self-hosted API sandboxes
              </div>
              <h1>
                One branch.
                <br />
                <em>One sandbox.</em>
              </h1>
              <p>
                Run a GitHub branch in its own Docker container. Edit code,
                watch the logs and share a preview on your own infrastructure.
              </p>
              <div className={s.actions}>
                <Start />
                <a href="#product">
                  Explore the platform <ArrowDown size={16} />
                </a>
              </div>
            </div>
            <Showcase />
          </div>
        </section>
        <TechnologyBands />
        <div className={s.middle}>
          <div className={s.reading}>
            <section id="product">
              <div className={s.kicker}>01 / Product</div>
              <h2>
                Share a running API, <em>skip the setup guide.</em>
              </h2>
              <p>
                Give a reviewer a link to the branch you built. They can try the
                API without installing its dependencies or recreating your local
                environment.
              </p>
              <ul>
                {(
                  [
                    [Box, "A separate container for each sandbox"],
                    [Database, "An optional database for test data"],
                    [Globe, "A preview link for the running application"],
                  ] as const
                ).map(([Icon, label]) => (
                  <li key={label}>
                    <Icon size={19} />
                    {label}
                  </li>
                ))}
              </ul>
            </section>
            <section id="workflow">
              <div className={s.kicker}>02 / How it works</div>
              <h2>From repository to running environment.</h2>
              <Workflow />
            </section>
            <section id="features">
              <div className={s.kicker}>03 / Features</div>
              <h2>
                Follow a change <em>from build to review.</em>
              </h2>
              <div className={s.build}>
                <strong>
                  <Layers size={17} /> Build sequence <small>Example</small>
                </strong>
                <code>
                  <span>01</span>Detect project with Railpack
                </code>
                <code>
                  <span>02</span>Build container image
                </code>
                <code>
                  <span>03</span>Start the application
                </code>
              </div>
              <p>
                Use Railpack for supported projects or supply a Dockerfile to
                control the build. Stream logs over WebSockets to see where a
                startup failed.
              </p>
              <div className={s.pair}>
                <article>
                  <GitBranch />
                  <h3>Keep edits on a branch</h3>
                  <p>
                    Edit a file in the workspace, review the diff and push a
                    commit to GitHub.
                  </p>
                </article>
                <article>
                  <Clock />
                  <h3>Limit sandbox lifetime</h3>
                  <p>
                    Idle environments can hibernate. Expiration retires
                    temporary sandboxes.
                  </p>
                </article>
              </div>
            </section>
            <section id="architecture">
              <div className={s.kicker}>04 / Architecture</div>
              <h2>On your own host.</h2>
              <p>
                The Go service builds the selected branch and starts a Docker
                container. PostgreSQL stores lifecycle history, Redis holds
                transient data and the gateway routes preview requests to the
                sandbox.
              </p>
              <div className={s.flow}>
                <Radio size={18} />
                GitHub <ArrowRight /> API Sandbox Links <ArrowRight /> Sandbox{" "}
                <ArrowRight /> Preview
              </div>
            </section>
          </div>
          <aside className={s.scenic} aria-label="Mountain landscape">
            <Landscape />
          </aside>
        </div>
        <section className={s.end}>
          <div className={s.inner}>
            <div>
              <h2>
                Give every repository <em>a place to run.</em>
              </h2>
              <p>Sign in with GitHub and choose your first branch.</p>
            </div>
            <Start />
          </div>
        </section>
      </main>
      <footer className={s.inner}>
        <div>
          <Brand />
          <p>Self-hosted previews for developers.</p>
        </div>
        <Share />
        <a href="/privacy">Privacy</a>
        <a href="/terms">Terms</a>
        <small>© {new Date().getFullYear()} API Sandbox Links</small>
      </footer>
    </div>
  );
}
