# Dashboard and profile UI refinement

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## Baseline and capability inventory

Inspected the worktree on `intelligence` at `81b1fc25eafa01ef5960d4d15ea378d55371aa3b`. There were 111 status entries before this task, including dashboard analytics and a modified environments proxy. The original repository and active builds are outside this change.

Go's protected router applies `requireUser`. It authenticates the session cookie, checks expiration and revocation and loads the user. The Next.js auth provider checks `/api/me` at navigation. The shared avatar and profile subscribe to the same SWR key. Authentication uses GitHub OAuth or the configured development login.

| Area | Available behavior |
| --- | --- |
| Account | GET /api/me returns username, email, avatar_url and avatarUrl, bio, pronouns, location, website, dev and identifiers. There is no separate display name or join date. |
| Identity | GitHub ID and avatar are available. Username is editable and can differ from the GitHub login. Development authentication can generate a synthetic identity. No scope, repository permission or token health report exists. |
| Editing | PUT and PATCH /api/me update username, bio, pronouns, location and website for the session user. The former /api/user/me URL rewrites to /api/me. Go trims text and limits these fields to 100, 500, 64, 120 and 512 bytes respectively. Website requires HTTP or HTTPS. |
| Security | DELETE /api/me deletes the signed-in account and clears the cookie. Sign out exists in the shared header. No session inventory, password editor or remote preferences API was found. ThemeToggle uses local device storage. |
| Workspace | /api/environments lists authorized sandboxes. /api/user/invites proxies pending invitations. POST /api/invitations/{id}/accept and /reject check the current user. /api/user/activity combines visible project events and creation dates with sandbox creation dates. This is a limited workspace feed, not a complete personal audit log. |

## Dashboard investigation

Go `sandboxJSONWithProject` supplies `url` from the configured public base and sandbox path or the sandbox hostname and configured gateway port. `internal_port` is a separate runtime field. Next.js GET /api/environments forwards the authenticated request to GET /api/sandboxes and returns the list under `sandboxes`. SWR refreshes it every three seconds. The dashboard counts running rows from status. Its old summary suffix was a literal `live on port :8090`, independent of that count, the URL and runtime metadata.

The card mapper also synthesized a local URL and injected a fixed port into some returned URLs. It exposed the full result in link text and tooltip. Profile repeated the fallback as repository text. The landing example and sandbox detail fallback also reference a local gateway outside these target pages. No gateway, container, routing, host generation or backend changes are required.

## Implementation

- `frontend/app/(main)/dashboard/page.tsx`, `frontend/lib/sandbox-list.ts` and `frontend/components/SandboxStatus.tsx` share list and lifecycle presentation. The summary counts running rows. Open and copy use the original HTTP(S) `publicUrl` or `url`, without adding or removing any host, path or port. Visible link text is **Open preview**. Hibernated links retain their wake notice. Queued and building cards say **Starting preview**. Missing URLs and inactive states show **Preview unavailable**. Preview availability is based on state and URL presence. There is no separate health probe.
- `frontend/app/(main)/profile/{page,Workspace,ProfileDialog}.tsx` and `frontend/lib/profile.ts` organize account and contact details, invitations, recent and all sandboxes, activity and settings. They reuse status badges, theme toggle, toast notifications, native modal dialogs, existing typography, surfaces, rounded panels and focus colors. The activity grid counts dated events from the available feed. The footer links in `frontend/app/(main)/layout.tsx` wrap on narrow screens.
- `frontend/lib/auth.tsx` shares the profile request with SWR on /profile. Unauthorized responses retain login redirection. Transient errors allow retry. Editing submits only the five supported fields, validates UTF-8 byte lengths and website URLs, and updates cached profile data from the successful response. The deletion dialog still requires the exact account confirmation. Settings use the existing local theme mechanism.
- `frontend/app/api/user/activity/route.ts` accepts an optional projects-only scope so the profile can reuse its sandbox list. Missing timestamps no longer default to the present. Individual project audit fetches remain best effort. The default route retains the combined feed.
- `frontend/app/api/user/invites/route.ts` returns only the invitation ID, role and project name used by this page. The separate projects invitation route is unchanged. Go preloads the inviter, whose model previously allowed encrypted GitHub credentials in JSON. The only backend application change is a JSON exclusion on `User.GithubToken` in `backend/internal/db/models.go`. It leaves storage, OAuth, ownership checks and schema untouched. The regression test is `backend/internal/db/invitation_json_test.go`.
- `frontend/lib/__tests__/dashboard-profile.test.ts` covers preview destinations, unavailable states, validation and provider identity. The existing editable username is displayed as the account name. It is never used to invent a GitHub handle. OAuth identity is indicated conservatively from provider metadata. Development-only identities are not labelled as GitHub sign-ins.

## Checks and visual inspection

Tested an isolated Next.js production build in Chrome using disposable Go, PostgreSQL, Redis and Docker fixtures on loopback. No live account or production deployment was used. Inspected full-page screenshots and checked the document width at each viewport.

| Viewport | Dashboard | Profile |
| --- | --- | --- |
| Desktop 1440 × 900 | PASS | PASS |
| Laptop 1366 × 768 | PASS | PASS |
| Tablet 768 × 1024 | PASS | PASS |
| Mobile 390 × 844 | PASS | PASS |

No horizontal page overflow or overlapping sections were observed. Checked mobile editing and navigation, theme switching, long strings, missing email, avatar fallback and an empty account. The first pass found a blank avatar on failed image requests. The final pass showed initials. The test browser blocked external images and fonts. GitHub identity rendering used a controlled response. Live GitHub OAuth and remote avatar delivery are **NOT VERIFIED**.

The browser opened the running preview through the test gateway and received the test application's response. The copied URL matched the supplied address including its test port. Search and workspace navigation worked. A delayed profile request, simulated HTTP failures, retry and validation exercised error handling. One initial GET /api/me was observed. A real authenticated save persisted across reload, with no ID in its request. Both invitation decisions succeeded. An alternate user saw an empty sandbox list. A wrong confirmation kept deletion disabled, and deletion of a disposable test user ended that session.

| Check | Result |
| --- | --- |
| npm test | PASS, 44 tests across 10 files |
| tsc --noEmit --incremental false | PASS |
| ESLint on all changed frontend files | PASS |
| npm run lint across the frontend | FAIL, 58 errors and 53 warnings in untouched files including project pages, sandbox detail, theme and existing test scripts |
| npm run build | PASS, isolated standalone production build |
| go test ./internal/api ./internal/db | PASS |
| TestAnalyticsStack with Chrome | PASS, 39.67 s. Shared sandbox list, analytics, filters, mobile navigation, retry and restart/delete confirmation dialogs checked. Both dialogs were dismissed. |
| git diff --check | PASS |

## Acceptance review

| Criterion | Result | Evidence |
| --- | --- | --- |
| 1. Dashboard infrastructure labels removed | PASS | Rendered text and tooltips checked with a port-bearing fixture. |
| 2. Preview resolution preserved | PASS | Exact URL and clipboard checks, including a real gateway request. |
| 3. Availability reflects sandbox state | PASS | Running, hibernated, failed and building fixtures plus missing-URL and queued tests. |
| 4. Existing dashboard actions | PASS | Open preview, copy, search and open workspace exercised. |
| 5. Authenticated profile ownership | PASS | Tested separate accounts and session-scoped updates. |
| 6. Existing profile features | PASS | Edit, save, tabs, theme, activity, invitations, navigation and confirmed deletion exercised. |
| 7. No unsupported controls | PASS | Controls mapped to existing APIs or local theme settings. |
| 8. Change isolation | PASS | Compared status and pre-existing file checksums. Only the dashboard and Go model overlap earlier modifications. No infrastructure edits. |
| 9. Requested checks executed | PASS | All requested commands ran. Repository-wide lint remains a failing check. |

## Remaining limits

A destination URL can still contain a necessary port in the clipboard or browser status bar. The original backend URL remains authoritative. The activity grid reflects available workspace records and cannot establish a complete year of history. Actual sandbox restart, deletion and wake operations were not performed for this presentation change. No live deployment was requested.
