# Peloton Workout Report

A personal workout report hosted on GitHub Pages. The scheduled GitHub Actions workflow refreshes workout history, badges, and streaks from Peloton, commits the generated JSON, and deploys the report. Changes under `docs/` also trigger a deployment.

## GitHub setup

1. In **Settings → Pages**, set the build source to **GitHub Actions**.
2. Add the Peloton Bearer token as an Actions secret named `PELOTON_TOKEN`. Do not put the token in the repository, workflow files, or Pages output. For local use, the collector reads `collector/peloton_token.txt`; that file is ignored by Git.
3. Ensure the repository Actions setting permits the workflow’s `GITHUB_TOKEN` to write contents. The refresh job needs this permission to commit updated workout data to `main`.
4. Keep the `github-pages` deployment environment available for the Pages deploy job.

The workflow refreshes daily at 07:00 UTC. You can also run **Actions → Refresh Peloton data → Run workflow** on `main`.

## Custom domain and Cloudflare

The intended site is [https://peloton.guitard.ca/](https://peloton.guitard.ca/). The repository’s **Settings → Pages** already has this custom domain configured; a CNAME file is not used by this GitHub Actions publishing workflow. In Cloudflare, set a CNAME for `peloton` pointing to `ericguitard.github.io`. Check that Cloudflare proxy or redirect rules do not forward visitors to `guitard.ca`; using DNS-only while GitHub verifies the record and provisions HTTPS is a useful troubleshooting step.

The deployment workflow checks the report and `data/peloton_data.json` at the custom domain after publishing. To enable targeted cache purges in Cloudflare, configure:

- Actions variable `CLOUDFLARE_ZONE_ID` for the `guitard.ca` zone.
- Actions secret `CLOUDFLARE_API_TOKEN` with only the Cloudflare cache purge permission for that zone.

The purge is skipped when either value is missing. Never place the token in a variable or commit it to the repository.

## Privacy and maintenance

### Automatic special-event badges

Every Update fetches Peloton achievements and checks [Pelo Buddy’s badge catalogue](https://www.pelobuddy.com/list-peloton-badges/) for special events, including not-yet-earned badges. Existing catalogue cards are matched and refreshed across every year; new current-year and future events are discovered automatically. Peloton alone supplies earned counts. New Peloton event templates are also discovered directly, including older events earned later.

2027 and later years require no annual code edit: year navigation is built from the refreshed badge catalogue, independently of whether workouts exist in that year. A newly listed year becomes navigable while the selected year is preserved. The allowed upcoming year advances with the current UTC calendar year, so next-year badges can appear before January; badges and images appear once Peloton or the public catalogue supplies them.

Artwork is re-fetched on every Update from approved public image stores without Peloton credentials, even when its URL is unchanged. Up to four public requests run concurrently. Peloton artwork is preferred, with a matching public catalogue copy as fallback if it is unavailable. Verified raster files are stored under `docs/badges/synced/` with content hashes in their names; workout JSON carries only small image paths. Changed artwork gets a new filename so browser/CDN caches cannot keep showing an old image. The report replaces existing artwork and adds new cards on refresh. Historical cards remain available, and changing earned status does not move the selected year.

If the catalogue layout changes, a required source is unavailable, or new artwork cannot be safely loaded, Update fails visibly and retains the previous report. It never converts a failed Peloton response into an all-unearned catalogue. New unsupported image hosts require review before use.

The report and `docs/data/peloton_data.json` are public. Workout history, badges, streaks, and the Peloton username in the JSON can be viewed by anyone. The page asks search engines not to index the data, but this does not make it private. Remove the public data or change hosting if you do not want it publicly available.

Peloton’s API is unofficial and may change. If the collector fails, check the Actions run and refresh `PELOTON_TOKEN` if Peloton has expired it. The workflow pins third-party actions to commit SHAs; Dependabot checks for updates weekly.

### Annual challenge synchronization

Each Update discovers joined Annual challenges from Peloton and reads their full
reward tiers, goals and credited progress. No future-year goal is assumed. Once
Peloton lists a new Annual challenge and you have joined it, its year is added
automatically, even before the first workout of that year. Completed Annual
records remain in the Annual history and are refreshed by their known challenge
IDs on subsequent Updates; completed cards remain hidden from Active Challenges.
The Annual panel uses Peloton totals independently of workout filters. Older
workout years without a saved Peloton goal are labelled Workout History rather
than assigned an invented goal or earned status. If challenge data cannot be
refreshed, Update reports failure and keeps the previous published workout data.

### Monthly challenge synchronization

Update rebuilds Active Challenges from Peloton's fresh joined-challenge catalogue
and reads each challenge's full reward tiers and credited progress. There is no
fixed list of monthly names, IDs, disciplines or years: 2027 and future months
are discovered when available and active. Membership must be confirmed in both
the catalogue and fresh details; this report never joins challenges for you.
Completed, expired, upcoming and no-longer-joined cards are omitted. Changed goals,
new challenge types and zero credited progress are supported. Collection failures
preserve the previous published snapshot rather than report a successful stale sync.
