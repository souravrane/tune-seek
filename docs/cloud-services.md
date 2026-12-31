# Cloud services

What runs where, and where to look when something needs changing. Nothing is deployed yet: fill in the blanks at launch. Never write passwords or connection strings in this file.

## At a glance

| Part | Service | Plan | Address |
|---|---|---|---|
| Website (`frontend/`) | Vercel | Free (Hobby) | https://tuneseek.souravrane.com (planned) |
| Backend (`backend/`) | Render, service `tuneseek-api` | Free | _fill in: https://….onrender.com_ |
| Database | MongoDB Atlas | Free cluster, 512 MB | _fill in: cluster name_ |
| Keeps the backend awake | An uptime monitor, such as UptimeRobot | Free | _fill in: which one_ |
| Domain `souravrane.com` | Namecheap (its name servers answer for the domain) | Existing | Record for `tuneseek`, pointing at Vercel |
| Code | GitHub | | https://github.com/souravrane/tune-seek |

```
Visitor's browser ──> Vercel   (the page itself, at tuneseek.souravrane.com)
        │
        └───────────> Render   (matching and admin) ──> MongoDB Atlas (songs and fingerprints)
                         ▲
                Uptime monitor, every 5 minutes
```

## Settings on each service

**Vercel**

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| `NEXT_PUBLIC_API_URL` | The Render address, no trailing slash. Redeploy after changing it |
| Domain | `tuneseek.souravrane.com` |

**Render** (created from `render.yaml`)

| Setting | Value |
|---|---|
| `MONGODB_URI` | Connection string from Atlas. Secret |
| `ADMIN_PASSWORD` | Long and random; this unlocks `/admin`. Secret |
| `ALLOWED_ORIGINS` | `https://tuneseek.souravrane.com` |
| `MATCH_MIN_SCORE` | From the mic test |
| `MAX_SONGS` | `20` |

**MongoDB Atlas:** AWS Singapore (`ap-southeast-1`), the same region as Render; a database user with a generated password, and network access from anywhere, because Render's free plan has no fixed address.

**Uptime monitor:** requests `<Render address>/health` every 5 minutes.

## Limits worth remembering

- **Render** sleeps after 15 minutes without requests and takes about a minute to wake, which is what the monitor prevents. Its 750 free hours a month cover one always-awake service, not two.
- **Render** has 512 MB of memory and a tenth of a CPU: about 2 to 4 seconds a match, and roughly 12 seconds per minute of music when adding a song.
- **Atlas** holds 512 MB, far more than 20 songs need. It pauses a free cluster after 30 days without connections; the uptime monitor keeps the backend, and so the database, in use.

## Common changes

| To do this | Go here |
|---|---|
| Add or remove songs | `/admin` on the website |
| Change the admin password | Render, `ADMIN_PASSWORD` |
| Make matching stricter or looser | Render, `MATCH_MIN_SCORE` |
| Move the website to another address | Vercel domain, the DNS record, then `ALLOWED_ORIGINS` on Render |
| See why matching fails | Render logs |

Deployment steps are in the [README](../readme.md).
