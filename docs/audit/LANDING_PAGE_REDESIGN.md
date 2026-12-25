# Landing page visual redesign V2

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


[Open the local preview](http://127.0.0.1:18781/) · [Source](landing-v2/source/) · [Features and artwork](landing-v2/features.png)

**Applied to the working frontend.** The approved wider V2 files now serve as the source for `/` in `frontend/app` on branch `intelligence`. All seven files match the preview snapshot. The local preview link still points to the isolated copy. Existing changes were preserved. No commit, push or deployment.

**PASS** The working frontend passed TypeScript, scoped ESLint, all 44 tests and the production build. The generated root HTML contains the approved headline, interactive example, GitHub entry, technology bands and mountain panel. Browser evidence below comes from the matching preview build.

## Wider V2 and technology bands

[Light desktop](landing-v2/light-1440-animated.png) · [Dark widescreen](landing-v2/dark-1920-animated.png) · [Mobile bands](landing-v2/light-390-bands.png)

The content width increased from 89% capped at 1,280 px to 94% capped at 1,740 px. Typography and the workspace grow with the viewport. TechnologyBands.tsx adds two opposing diagonal CSS loops below the hero. The pause button controls both. Reduced motion displays a wrapped list and duplicate copies are hidden from assistive technology.

The names are a source-verified snapshot. Language adapters and framework detection follow language_adapter.go and language_detector.go. Sidecar versions follow sidecar_database.go and builder choices follow builder_resolver.go. Platform names identify tools the project uses. Detection alone does not promise an automatic build. Individual runtime versions and host installations were not tested.

**PASS** Chrome checked light and dark layouts at seven widths from 360 through 1920 px. Both rows moved in opposite directions at 390, 1440 and 1920 px and stopped on pause. Reduced motion, navigation, scoped lint on all five candidate components, TypeScript, 44 tests, production build and Git whitespace checks passed. The full-lint and live authentication limitations below remain.

## Design and implementation

The original root relied on remote imagery and a floating log panel. Trial 2 put the landscape behind a centered demo. Both made visitors scroll through repeated centered sections. V2 gives the product and illustration separate roles.

- **page.tsx and icon.svg** introduce a mountain wordmark, left-aligned headline and interactive workspace. The reading column covers benefits, a five-step workflow, an example build, Git and lifecycle features, and the architecture. A silhouette closes the page above the legal and sharing links.
- **Showcase.tsx** provides workspace and log output, repository URL and branch, sandbox dashboard and API response views. These are labeled interactive examples based on the upload, dashboard and workspace interfaces. No private screenshots, live operational data or user identifiers are used. The application uses a URL and branch picker. The demo avoids inventing a repository browser, interactive shell or Monaco integration. The builder resolver supports explicit Nixpacks selection, so no automatic fallback is advertised.
- **Landscape.tsx** renders deterministic inline SVG ridges, reusable pine silhouettes, sun, grain and fog. The existing frontend had no public artwork directory. The new illustration uses warm peach and forest green by day and burgundy, amber and deep shadow at night. A sticky panel follows the reading column at widths of 991 pixels and up. At smaller sizes, a horizontal scene follows the introduction with separate adjustments to the sun and ridges so that the forest stays visible.
- **Actions.tsx** uses the existing theme toggle, auth provider and GitHub entry. The layout's startup script and theme provider read the saved asl_theme preference or the system default. No additional theme requests. Menu dismissal, link copying, motion control and workflow selection are local interactions.
- **landing.module.css** scopes colors and transitions. CSS moves the mist, clouds and ridges at different speeds, varies the sunlight and pulses the illustrative cursor and status. The pause control and document visibility handler stop ambient motion. Reduced motion disables animations. Scroll-linked headings use feature detection. The SVG is server rendered with the initial document, with no external image download or client animation loop. The existing fonts and providers remain. No new dependency.

## Acceptance checks

| Requirement | Result | Evidence |
| --- | --- | --- |
| Distinct visual identity and varied layout | PASS | Reviewed both palettes, split hero, interactive workflow, build example, feature pair and closing treatment. |
| Light and dark themes | PASS | Chrome switched to dark, persisted after refresh and followed a fresh dark system preference. Both themes rendered at six sizes. |
| Persistent artwork outside hero | PASS | Right-side placement and sticky offset checked after 680 pixels of scrolling on all three desktop sizes. See the Features screenshot for the later position. |
| Continuous motion | PASS | Chrome measured changing fog transforms, active animations and pause/resume control behavior. Background-tab suspension was reviewed in code. |
| Reduced motion | PASS | Zero active main-content animations in reduced-motion mode. |
| Accurate product presentation | PASS | Checked dashboard, upload, editor, logs, preview, auth and builder behavior against source. Demonstrations are illustrative. |
| Entry and navigation | PASS | Sign in opened /login with GitHub link. OAuth entry returned 302 to GitHub. A separate intercepted click verified logout-marker removal. Simulated /api/me switched all three CTAs to /dashboard. Section links, example views, workflow buttons, mobile Escape, copy and legal links passed. |
| End-to-end authentication | NOT VERIFIED | No account consent, provider callback, real session or authenticated dashboard visit. Existing Go callback redirects to /dashboard?authed=1 after successful exchange. |
| Responsive behavior | PASS | All twelve theme and size combinations rendered in Chrome. No horizontal overflow in the document, main, figure or example code. |
| Keyboard and contrast basics | PASS | Tab reached the skip link and visible focus, Escape dismissed the menu. Primary, muted, accent and green text on the page background measured at least 5.4 to 1 in light and 9.7 to 1 in dark mode. No formal screen-reader audit. |
| Build and automated tests | PASS | Isolated production build, TypeScript without emit, ESLint on the four candidate TSX files, 44 tests across 10 files, and Git whitespace check passed. |
| Full frontend lint | FAIL | 58 errors and 38 warnings outside the candidate files. |
| Clean console | FAIL | Existing anonymous /api/me check returned 401 on signed-out loads. No hydration error observed. |
| Change isolation | PASS | Compared Git status with baseline and candidate files with the built copy. The active application and infrastructure were untouched. |
| All unrelated workflows | NOT VERIFIED | No exhaustive end-to-end regression run against signed-in operations. |
| Production performance | NOT VERIFIED | One local run reached DOMContentLoaded in 593 ms on desktop and 370 ms at mobile width. Initial document transfer was about 25.5 KB on desktop. These are local observations, with no real-device GPU or field benchmark. |
| Report and evidence | PASS | Candidate files and screenshots are linked here. |

## Chrome evidence

Full-page screenshots capture a single position of the sticky panel. Use the interactive page to see it follow the text.

[Light desktop](landing-v2/light-1440-full.png) · [Dark desktop](landing-v2/dark-1440-full.png) · [Light mobile](landing-v2/light-390-full.png) · [Dark mobile](landing-v2/dark-390-full.png)

| Viewport | Light | Dark |
| --- | --- | --- |
| 1440x900 | [Hero](landing-v2/light-1440.png) · [Scene](landing-v2/light-1440-side.png) | [Hero](landing-v2/dark-1440.png) · [Scene](landing-v2/dark-1440-side.png) |
| 1366x768 | [Hero](landing-v2/light-1366.png) · [Scene](landing-v2/light-1366-side.png) | [Hero](landing-v2/dark-1366.png) · [Scene](landing-v2/dark-1366-side.png) |
| 1024x768 | [Hero](landing-v2/light-1024.png) · [Scene](landing-v2/light-1024-side.png) | [Hero](landing-v2/dark-1024.png) · [Scene](landing-v2/dark-1024-side.png) |
| 768x1024 | [Hero](landing-v2/light-768.png) · [Scene](landing-v2/light-768-side.png) | [Hero](landing-v2/dark-768.png) · [Scene](landing-v2/dark-768-side.png) |
| 390x844 | [Hero](landing-v2/light-390.png) · [Scene](landing-v2/light-390-side.png) | [Hero](landing-v2/dark-390.png) · [Scene](landing-v2/dark-390-side.png) |
| 360x800 | [Hero](landing-v2/light-360.png) · [Scene](landing-v2/light-360-side.png) | [Hero](landing-v2/dark-360.png) · [Scene](landing-v2/dark-360-side.png) |

---

## Earlier review builds

# Landing page redesign trial

**Review only.** [Open the local trial](http://127.0.0.1:18779/) while the preview server is running. The current public route is unchanged. Branch `intelligence` at `81b1fc2` had pending changes before the trial. The isolated build uses a copy of the frontend in `tmp/landing-trial`. The [candidate files](landing-trial/source/) correspond to its App Router `app/` directory. Adoption requires a separate decision.

## Assessment and design

The original 1,332-line client page mixed navigation, unrelated remote images, an internal port, and promotional copy with product behavior. Some links sent visitors to the dashboard before authentication. The trial opens with the actual developer task of running a GitHub branch in isolation. A charcoal and amber diagram connects the branch, Docker runtime and preview. The product tour pairs setup problems with examples of editing, logs and sandbox management. A four-step workflow, feature benefits, self-hosted architecture, closing GitHub action and footer complete the page.

The review covered the Next.js 16 layout, theme and auth providers, toaster, global Tailwind styles, shared controls, login, dashboard, upload, sandbox list and workspace. It also covered Go authentication routes and builder selection. Repository and branch selection, container execution, WebSocket logs, editing, previews, hibernation and expiration inform the copy. The tour uses labeled examples based on the interfaces to avoid publishing account data. It makes no promises of a full shell, a particular editor engine, automatic Nixpacks fallback, guaranteed startup times or capacity.

## Candidate implementation

- `page.tsx` renders static sections, metadata and Open Graph text on the server. `icon.svg` carries the A mark. No verified canonical origin, public documentation route, public repository destination or suitable social card was established.
- `SandboxDiagram.tsx` draws the inline illustration. `Showcase.tsx` switches between workspace, build logs and sandboxes. `Actions.tsx` handles navigation, session-aware actions, theme and link copying.
- `landing.module.css` scopes typography, colors, focus and responsive layout. The trial uses the existing Inter and JetBrains Mono fonts, Lucide icons and theme control. No new dependencies, remote photography, animation library or product data fetches were added.
- The existing login page, GitHub entry, session handling, callback and dashboard destination remain intact. The Go callback checks state and redirects to `/dashboard?authed=1` following successful exchange. The trial uses the configured backend. Completing consent may leave the trial.

## Verification

| Requirement | Result | Evidence and limits |
| --- | --- | --- |
| Page, identity and product accuracy | PASS | Rendered production build reviewed against the above routes. Illustrative examples contain no private identifiers or operational statistics. |
| Responsive layout | PASS | Chrome rendered all five sizes below. Both document and main content widths equaled each viewport. |
| Navigation and tour | PASS | Playwright checked mobile menu opening, Escape, section anchors, tour switching, theme and copy. Login, terms, privacy and icon requests returned 200. |
| Signed-out GitHub entry | PASS | Three GitHub links. Actual authorization entry returned 302 to GitHub. A separate intercepted CTA click checked that the logout marker clears. |
| Signed-in presentation | PASS | A simulated authenticated session kept the page visible and showed three dashboard links. |
| Live OAuth and authenticated session | NOT VERIFIED | No GitHub consent, callback exchange or real signed-in dashboard visit. |
| Accessibility basics | PASS | Semantic headings, skip link, labeled controls, visible focus and reduced-motion rules inspected. Chrome exercised reduced motion and keyboard menu dismissal. |
| Assistive technology and formal contrast audit | NOT VERIFIED | No screen reader or comprehensive accessibility audit. |
| SEO and assets | PASS | Page title rendered, metadata inspected and icon served. |
| Clean browser console | FAIL | Existing anonymous session check returned HTTP 401. No JavaScript exception or broken visual asset observed. |
| TypeScript and scoped lint | PASS | `tsc --noEmit --incremental false` and ESLint on the four candidate TSX files passed. |
| Frontend tests | PASS | `npm test` passed 44 tests across 10 files. Browser checks covered the trial separately. |
| Full frontend lint | FAIL | `npm run lint` reported 58 errors and 38 warnings outside the proposed files. |
| Production build | PASS | `npm run build` in the isolated copy succeeded. Chrome exercised its standalone server. |
| Performance under production load | NOT VERIFIED | Local DOMContentLoaded was 678 ms in one run. No field measurements or load testing. |
| Change isolation | PASS | Baseline file hashes, Git status and `git diff --check` checked. Original root page matches HEAD. No backend, routing, deployment or shared application changes. |

## Rendered evidence

[Desktop 1440 × 900](landing-trial/1440.png) · [Laptop 1366 × 768](landing-trial/1366.png) · [Tablet 768 × 1024](landing-trial/768.png) · [Mobile 390 × 844](landing-trial/390.png) · [Small mobile 360 × 800](landing-trial/360.png) · [Dark theme](landing-trial/dark.png)

The screenshots show the local candidate. No replacement, commit, push or deployment was performed.

## Second trial based on the original layout

[Local preview](http://127.0.0.1:18780/) · [Candidate source](landing-two/source/) · [Desktop](landing-two/1440.png) · [Laptop](landing-two/1366.png) · [Tablet](landing-two/768.png) · [Mobile](landing-two/390.png) · [Small mobile](landing-two/360.png) · [Dark](landing-two/dark.png)

The isolated copy in `tmp/landing-two` restores the floating navigation, centered headline, cream background and coral logo. `Landscape.tsx` renders a local SVG sunset in place of the remote photo. `Showcase.tsx` replaces the terminal overlay with a labeled interactive example of sandboxes, workspace and build stages. The first preview and public application remain unchanged.

- **PASS** Production build, TypeScript, scoped ESLint, 44 frontend tests and Git whitespace check.
- **PASS** Chrome screenshots and width checks at the five sizes above, menu and Escape, anchors, theme, product views, copy, login and legal routes, GitHub redirect and simulated signed-in links.
- **FAIL** Anonymous session check still reports a 401 in the console.
- **NOT VERIFIED** Live consent and callback, formal accessibility compliance and production performance. Full frontend lint was not repeated for this revision. The first trial recorded unrelated failures.

### Trial 2 motion update

The same preview URL now serves the isolated build from `tmp/landing-motion`. The source in `landing-two/source` includes the update. CSS animates the headline, navigation, sunset, birds, product panels and build sequence. Scroll-linked entrances use view timelines where supported. Other browsers display the sections in place. Demo tabs remain user controlled.

**PASS** Chrome at 1440 and 390 pixels confirmed changing sun and bird positions, staged build rows, full sequence completion and zero active main-content animations after switching to reduced motion. The five-width browser suite, production build, scoped lint, TypeScript and 44 tests passed again. The signed-out 401 remains. Screenshots show the reduced-motion layout.
