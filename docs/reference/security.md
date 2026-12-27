# Security and login

Simposter is made for a home network. Out of the box it has **no login**: anyone who can reach its port can use it. That is fine on your own LAN, and it's how Radarr, Sonarr and most homelab tools start out.

If you open Simposter to the internet, turn on the login first, or put it behind a reverse proxy that has its own login.

## The login (optional)

**Settings → Security → Ask for a login.** The user name, password, proxy and local-network settings appear once it's ticked. Pick how people log in:

| Method | Use it when | How it works |
|---|---|---|
| **Simposter's login page** | You expose Simposter directly, or your proxy has no login of its own | A user name and password. The password is stored as a salted scrypt hash, never as text. Logging in gives the browser an `HttpOnly`, `SameSite=Lax` session cookie (marked `Secure` over HTTPS). |
| **My reverse proxy logs people in** | Authelia, Authentik, oauth2-proxy, Tailscale Serve, Cloudflare Access and similar | The proxy signs people in and passes the user name in a header (`Remote-User` by default). Simposter only believes that header from the proxy addresses you list. From any other address it's ignored and the login page is shown. |

When you turn it on, the browser you're using stays logged in, so you can't lock yourself out by saving.

!!! note "Docker"
    The image starts uvicorn with `--no-proxy-headers`, so only Simposter itself reads `X-Forwarded-For`, and only from the proxies you list.

```mermaid
flowchart TD
    R[Request] --> W{Webhook or Poster API address?}
    W -- yes --> S[Checked by its own secret or key<br>webhooks: a secret is required while the login is on]
    W -- no --> K{X-Api-Key matches?}
    K -- yes --> OK[Let in]
    K -- no --> P{Proxy method and the request<br>comes straight from a listed proxy<br>with the user header?}
    P -- yes --> OK
    P -- no --> C{Valid session cookie?}
    C -- yes --> OK
    C -- no --> L{"Don't ask on my local network"<br>on, and a direct connection<br>from a private address?}
    L -- yes --> OK
    L -- no --> D[API: 401 · Page: login page]
```

### What still works without logging in

- **Webhooks** (`/api/webhook/radarr`, `sonarr`, `tautulli`, `jellyfin`): they check the webhook secret from Settings → Automation. **While the login is on, a webhook secret is required**: with none set, webhooks are refused, so set one and add it to Radarr, Sonarr and your other webhooks before (or right after) turning the login on.
- **The Poster API** (`/poster`, `/api/poster/...`): it checks its own key when one is set.
- The login page itself and the app's static files.

### Other protections while the login is on

- **Failed logins:** after 5 wrong tries for one user name from one address in 15 minutes, or 30 wrong tries for any names, that address waits 15 minutes. Every failed name also gets a short, growing delay. Behind a reverse proxy, list the proxy (proxy method) so the lock applies to the real visitor's address and not the proxy's.
- **Changes need the page's own origin:** a change made with the session cookie (save, send, delete) must carry the browser's `Origin` or `Sec-Fetch-Site` header from Simposter's own address. A form on another site can't fake that, on top of the cookie's `SameSite=Lax` and the cross-site guard.
- **Any change to the Security settings, and making or removing an API key,** asks for the current password once one is saved, also while the login is off. Wrong passwords there count as failed logins.
- **New password, new user name, or turning the login on:** every other browser is logged out. Turning it on also removes an API key made while it was off.

### API key for scripts

Optional, and only shown while the login is on: **Settings → Security → API key → Make a key.** It's for your own scripts and tools (curl, Home Assistant…) that call Simposter's settings and library API. Webhooks don't need it (they use the webhook secret), and neither does the Poster API (it has its own key). Send it in an `X-Api-Key` header. Simposter only keeps a fingerprint, so the key is shown once; make a new one if you lose it.

| Key | Where | What it opens |
|---|---|---|
| Webhook secret | Settings → Automation | The webhook addresses only |
| Poster API key | Poster API page | The `/poster` image addresses only |
| API key | Settings → Security | The whole API, like a logged-in browser |

```bash
curl -H "X-Api-Key: sk_..." http://simposter:8003/api/version-info
```

### "Don't ask on my local network"

Off by default. When on, a browser that connects **straight** to Simposter from a private address (192.168.x.x, 10.x.x.x, 172.16–31.x.x, localhost) gets in without a login. Anything that comes through a reverse proxy (from a listed proxy address, or with `X-Forwarded-For`, `X-Real-IP` or `Forwarded`) always needs a login, so turning this on never opens Simposter to people coming in through your proxy.

!!! warning
    With this on, a web page you visit can reach Simposter through your browser again, as with the login off. Leave it off if you can.

### Locked out?

Start the container with `SIMPOSTER_AUTH=off`. The login is ignored while it's set; log in, fix the password in Settings → Security, then remove the variable and restart. Deleting `settings/auth.json` in your config folder also turns the login off.

The login settings live in `settings/auth.json` and the sessions in `settings/auth.db`, both readable only by Simposter's user. They are **not** part of a database download, a backup or a restore.

## Addresses

With the login off, a web page could try a trick called DNS rebinding: it points its own name at your Simposter's address so your browser treats Simposter as part of that page. To stop it, Simposter only answers to:

- an IP address, `localhost`, or a name with no dot (`unraid`, `simposter`, a Docker service name),
- names ending in `.local`, `.lan`, `.home`, `.home.arpa`, `.internal`, `.intranet`, `.localdomain`, `.corp`, `.private`, `.test` or `.ts.net`,
- names you list in `ALLOWED_HOSTS` (or `ALLOWED_ORIGINS`).

Using your own domain (like `simposter.example.com`) without the login? Add it:

```yaml
environment:
  - ALLOWED_HOSTS=simposter.example.com
```

Webhook and Poster API addresses are always answered, whatever name they're called by. With the login on (and "Don't ask on my local network" off) the check isn't needed and is skipped.

## Headers on every response

- `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.
- SVG files are served with a sandboxing `Content-Security-Policy`, so a script inside one can't run.
- `FRAME_ANCESTORS` (optional) sets who may show Simposter in a frame. Unset, any page may, which dashboards like Homarr and Organizr rely on.
