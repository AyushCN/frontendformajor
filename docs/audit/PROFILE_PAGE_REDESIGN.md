# Profile workspace applied to /profile

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


The reviewed layout is now in `frontend/app/(main)/profile` in the working copy. The running service has not been restarted. No commit, push, infrastructure change or deployment was performed.

## Refinements

The profile uses the shared account request and theme. Optional details stay hidden when absent. Website links use the existing HTTP(S) validator, reject embedded credentials and identify external navigation. The header and GitHub section share the same authenticated profile data. A refresh action retries the profile request when provider identity is unavailable. No separate join date, verified GitHub login or repository permission list is available from the current Go response.

The Next.js invitation proxy additionally passes through the existing expiry timestamp. The UI checks it at click time, locks pending responses and refreshes stale invitations. The Go service still owns authorization. Its pending list excludes expired invitations. Its accept path checks expiration, while its reject path checks ownership without rechecking expiry. This frontend change cannot enforce server-side expiry if a rejection races the deadline.

Independent invitation, sandbox and project activity requests provide localized retry feedback. Project events remain visible when sandbox loading fails and vice versa. The last five dated events use type-specific icons and local timestamps. Sandbox rows use creation time, branch and the returned status. The new presentation helpers exclude invalid dates, raw audit references and infrastructure-like labels. No sample data was copied into the profile implementation.

## Applied build verification

| Area | Result | Evidence |
| --- | --- | --- |
| Layout and color scheme | PASS | Compared Chrome renders against the earlier review at 1440, 1366, 768, 390 and 360 pixels in both themes. Checked for horizontal overflow including a long username, email and branch. |
| Loading and error recovery | PASS | Profile retry, GitHub refresh, independent invitation, sandbox and activity errors, empty responses, stale invitations and duplicate clicks tested with intercepted API responses. |
| Interactions | PASS | Browser tests exercised keyboard and mobile navigation, theme selection, editing, pending lock, validation, save failure and success, invitation acceptance and decline, cancel and deletion confirmation guard. Checked the sandbox detail link. |
| Authentication and real account mutations | NOT VERIFIED | Real signed-out redirect passed. Browser tests for signed-in behavior used fixtures only. No actual account was edited or deleted and no real invitations were changed. |
| Checks | PASS | 47 frontend tests, targeted Go identity, update/delete and collaboration tests, scoped ESLint, TypeScript and Git whitespace check. Production build passed in an isolated copy with matching profile and invitation proxy files. |
| Repository-wide frontend ESLint | FAIL | Existing 58 errors and 38 warnings outside the updated files. |

Chrome screenshots use test data only. [Desktop light](profile-applied/light-1440.png) · [Desktop dark](profile-applied/dark-1440.png) · [Mobile light](profile-applied/light-390.png) · [Mobile dark](profile-applied/dark-360.png)

---

## Earlier design trial


[Local screenshot gallery](http://127.0.0.1:18784/) · [Isolated profile](http://127.0.0.1:18783/profile) · [Source](profile-review/source/)

**Review only.** The candidate runs in `tmp/profile-review` on the existing Next.js route. Its API client still requires an authenticated session. The local origin may redirect to login. The gallery contains 19 rendered Chrome screenshots using intercepted test responses. Its names, invitations and events are test fixtures. No sample data is embedded in the profile implementation.

## Baseline and scope

The worktree on `intelligence` at `81b1fc2` had 135 pending entries, including changed profile, auth and invitation files. The trial started from this working frontend without local environment files or previous build output. Checksums of the three original profile files remained unchanged. No production, backend, database, routing, OAuth, Docker or shared UI edits. No commit, push or deployment.

The previous page placed a compact identity panel beside repeated bordered panels and a 365-day heatmap. Its data includes creation dates and best-effort activity from visible projects. Days without results cannot establish inactivity. The new design gives the username, email, sign-in identity, bio and edit action the full header width. Account details and invitations share one row on desktop. The sandbox list and the five most recent dated workspace events follow. Dividers separate sections. A native section selector replaces the navigation row on small screens.

## Capabilities checked before implementation

| Source | Verified contract and design choice |
| --- | --- |
| Go router, requireUser and sessionUser | Protected handlers use the user from the session cookie after authentication, expiry and revocation checks. No ownership ID is submitted by the profile. |
| GET /api/me and shared useCurrentProfile | Username, email, avatar aliases, bio, pronouns, location and website. The response has no separate display name, account date, scope list or reliable GitHub handle. The existing githubIdentity helper avoids deriving a login from the editable username. No identifiers are rendered as account details. |
| PUT or PATCH /api/me | The existing dialog sends only username, bio, pronouns, location and website via PUT. Reuses UTF-8 limits, URL checks, in-flight lock, cache update and success and failure feedback. Email remains read-only. |
| GET /api/user/invites | The proxy reads pending invitations. Existing accept and reject POST actions use invitation IDs. The trial removes successful responses from cache and refreshes sandbox access after acceptance. |
| GET /api/environments and /api/user/activity?scope=projects | Reuses sandbox creation records and the project activity feed. Displays recent and all sandboxes, status, branch, date, links and creation entry point. The partial feed is labeled workspace activity. |
| ThemeProvider and sign-out | Existing light and dark theme selection stored on this device. Sign-out remains in the shared header. No notifications or session-management controls invented. |
| DELETE /api/me | Existing permanent deletion flow retained under Preferences behind exact typed confirmation. No deletion request was sent in testing. |

## Components

The four [candidate files](profile-review/source/) correspond to `frontend/app/(main)/profile/` in the isolated copy. `page.tsx` owns identity, account navigation, invitations, connection and preferences. `Workspace.tsx` owns sandbox rows, retry and activity. `ProfileDialog.tsx` retains the existing modal and adds larger fields, busy state and motion-safe feedback. `profile.module.css` uses existing warm and graphite surfaces, primary rose accents and rounded buttons. No dependency or theme provider was added.

## Verification and remaining limits

| Requirement | Result | Evidence |
| --- | --- | --- |
| Visual hierarchy and secondary activity | PASS | Reviewed the full-width header, divided overview, compact history, empty state, preferences and dialogs. |
| Light and dark responsiveness | PASS | Chrome rendered the five sizes below in both themes. Document widths matched each viewport. |
| Identity, email and GitHub presentation | PASS | Response fixtures for provider-linked and development users, missing fields and failed avatar fallback. One initial profile GET. No visible fixture identifiers. |
| Account navigation and accessibility basics | PASS | Keyboard activation, Escape, native section selection, labeled controls, visible focus, alert feedback and reduced-motion styling. |
| Edit and save | PASS | Intercepted requests checked blank name, invalid website, exact five-field payload, pending lock, failed save, retry and successful cache update. |
| Invitations and account actions | PASS | Tested failed acceptance, retry, acceptance, decline, empty state, sandbox navigation, theme persistence in local storage and cancellation of deletion. |
| Loading, errors and unauthorized route | PASS | Loading, empty data, transient failure and retry via browser fixtures. Real anonymous request redirected to login. |
| Real signed-in data and persisted mutations | NOT VERIFIED | No access to a signed-in session on this origin. No real profile, invitations or deletion were changed. |
| Screen-reader and full contrast audit | NOT VERIFIED | No formal accessibility audit. Shared status badge styles unchanged. |
| Automated checks | PASS | 44 tests across 10 files, TypeScript without emit, scoped ESLint and git diff --check passed. |
| Full frontend lint | FAIL | 58 errors and 38 warnings outside the candidate profile directory. |
| Production build | PASS | Isolated Next.js production build completed and served /profile. |
| Change isolation | PASS | Compared original profile hashes and Git status with baseline. Active routes remained untouched. |
| Complete unrelated end-to-end regression | NOT VERIFIED | Only the existing suite and targeted profile browser flows were exercised. |

## Screenshots

| Viewport | Light | Dark |
| --- | --- | --- |
| 1440x900 | [Light](profile-review/light-1440.png) | [Dark](profile-review/dark-1440.png) |
| 1366x768 | [Light](profile-review/light-1366.png) | [Dark](profile-review/dark-1366.png) |
| 768x1024 | [Light](profile-review/light-768.png) | [Dark](profile-review/dark-768.png) |
| 390x844 | [Light](profile-review/light-390.png) | [Dark](profile-review/dark-390.png) |
| 360x800 | [Light](profile-review/light-360.png) | [Dark](profile-review/dark-360.png) |

[Editor](profile-review/light-edit-1440.png) · [Mobile dialog](profile-review/dark-edit-390.png) · [Personal information](profile-review/details.png) · [GitHub](profile-review/github.png) · [Preferences](profile-review/preferences.png) · [Sandboxes](profile-review/sandboxes.png) · [Empty state](profile-review/empty.png)
