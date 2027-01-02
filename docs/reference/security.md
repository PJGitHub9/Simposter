# Security and login

Simposter is made for a home network. Out of the box it has **no login**: anyone who can reach its port can use it. That is fine on your own LAN, and it's how Radarr, Sonarr and most homelab tools start out.

If you open Simposter to the internet, turn on the login first, or put it behind a reverse proxy that has its own login.

## The login (optional)

**Settings → Login and security → Ask for a login.** The user name, password, proxy and local-network settings appear once it's ticked. Pick how people log in:

![Settings → Login and security](../images/settings-security.png)

| Method | Use it when | How it works |
|---|---|---|
| **Simposter's login page** | You expose Simposter directly, or your proxy has no login of its own | A user name and password. The password is stored as a salted scrypt hash, never as text. Logging in gives the browser an `HttpOnly`, `SameSite=Lax` session cookie (marked `Secure` over HTTPS, also behind a proxy). If you use a reverse proxy, list its address so failed logins count per visitor. |
| **My reverse proxy logs people in** | Authelia, Authentik, oauth2-proxy, Tailscale Serve, Cloudflare Access and similar | The proxy signs people in and passes the user name in a header (`Remote-User` by default). Simposter only believes that header from the IPs you list under **Reverse proxy IP**. From any other address it's ignored and the login page is shown. |

While no password is saved, whoever opens Settings → Login and security first can set one, so turn the login on before you open Simposter to the internet.

When you turn it on, the browser you're using stays logged in, so you can't lock yourself out by saving.

!!! warning "Before you use the proxy method"
    - List the proxy's **own address**, not a whole Docker network. Anything at a listed address can log in as anyone by sending the header. On Docker Desktop, rootless Docker and some IPv6 setups, visitors to a published port all seem to come from the Docker network's gateway (like `172.18.0.1`), so never list that one.
    - Set the proxy to **remove the header** from what visitors send, and to set it only after its own login. Authelia's and Authentik's example configurations do this.
    - Best: don't publish Simposter's port at all, so the proxy is the only way in.
    - The header has to be one your proxy sets after a login. Simposter refuses headers that every request has, like `Host`, `User-Agent` or `X-Forwarded-For`.

!!! note "Docker"
    The image starts uvicorn with `--no-proxy-headers`, so only Simposter itself reads `X-Forwarded-For`, and only from the proxies you list.

```mermaid
flowchart TD
    R[Request] --> W{Webhook or Poster API address?}
    W -- yes --> S[Checked by its own secret or key<br>both are required while the login is on]
    W -- no --> P{Proxy method and the request<br>comes straight from a listed proxy<br>with the user header?}
    P -- yes --> OK[Let in]
    P -- no --> C{Valid session cookie?}
    C -- yes --> OK
    C -- no --> L{"Don't ask on my local network"<br>on, and a direct connection<br>from a private address?}
    L -- yes --> OK
    L -- no --> D[API: 401 · Page: login page]
```

### What still works without logging in

- **Webhooks** (`/api/webhook/radarr`, `sonarr`, `tautulli`, `jellyfin`): they check the webhook secret from Settings → New titles. **While the login is on, a webhook secret is required**: with none set, webhooks are refused, so set one and add it to Radarr, Sonarr and your other webhooks before (or right after) turning the login on.
- **The Poster API** (`/poster`, `/api/poster/...`): it checks its own key. **While the login is on, a key is required**: with none set, every Poster API request is refused (also if you turn the Poster API on later), and Settings → Login and security and the Poster API page say so. Set a key on the Poster API page and add `&key=...` to the address in the apps that use it. With the login off and no key, anyone who can reach Simposter can load its posters.
- The login page itself and the app's static files.

### Other protections while the login is on

- **Failed logins:** after 5 wrong tries for one user name from one address in 15 minutes, or 30 wrong tries for any names, that address waits 15 minutes. Every failed name also gets a short, growing delay. Behind a reverse proxy, fill in **Reverse proxy IP** (with either method) so the lock applies to the real visitor's address and not the proxy's: otherwise a stranger's wrong passwords lock you out too.
- **Changes need the page's own origin:** a change made with the session cookie (save, send, delete) must carry the browser's `Origin` or `Sec-Fetch-Site` header from Simposter's own address. A form on another site can't fake that, on top of the cookie's `SameSite=Lax` and the cross-site guard.
- **Any change to the Security settings** asks for the current password once one is saved, also while the login is off. Wrong passwords there count as failed logins.
- **New password, new user name, or turning the login on:** every other browser is logged out.
- **Shared caches:** pages and images that needed a login are marked `private`, so a proxy or CDN doesn't keep them and hand them to someone else.

### Keys

| Key | Where | What it opens |
|---|---|---|
| Webhook secret | Settings → New titles | The webhook addresses only |
| Poster API key | Poster API page | The `/poster` image addresses only |

There's no key that opens the whole API: with the login on, everything else needs a logged-in browser or your proxy's login.

### "Don't ask on my local network"

Off by default. When on, a browser that connects **straight** to Simposter from a private address (192.168.x.x, 10.x.x.x, 172.16–31.x.x, localhost) gets in without a login. Anything that comes through a reverse proxy (from a listed proxy address, or with `X-Forwarded-For`, `X-Real-IP` or `Forwarded`) always needs a login, so turning this on never opens Simposter to people coming in through your proxy.

!!! warning
    A proxy or tunnel that adds none of those headers can't be told apart from a browser at home, and neither can visitors that Docker itself passes on from its gateway address (Docker Desktop, rootless Docker, some IPv6 setups). Never turn this on when Simposter can be reached from the internet.

    With this on, a web page you visit can reach Simposter through your browser again, as with the login off. Leave it off if you can.

### Locked out?

Start the container with `SIMPOSTER_AUTH=off`. The login is ignored while it's set, so anyone on your network can get in; changing the Security settings still asks for the current password. **Forgot the password?** Delete `settings/auth.json` in your config folder and restart: the login is then off, and you can set a new one.

The login settings live in `settings/auth.json` and the sessions in `settings/auth.db`, both readable only by Simposter's user. They are **not** part of a database download, a backup or a restore.

## Addresses

With the login off, a web page could try a trick called DNS rebinding: it points its own name at your Simposter's address so your browser treats Simposter as part of that page. To stop it, Simposter only answers to:

- an IP address, `localhost`, or a name with no dot (`unraid`, `simposter`, a Docker service name),
- names ending in `.local`, `.lan`, `.home`, `.home.arpa`, `.internal`, `.intranet`, `.localdomain`, `.corp`, `.private`, `.test` or `.ts.net`,
- names you list in `ALLOWED_HOSTS` (or `ALLOWED_ORIGINS`),
- while the login is on, the **Public address** you enter in Settings → Login and security.

Using your own domain (like `simposter.example.com`) without the login? Add it:

```yaml
environment:
  - ALLOWED_HOSTS=simposter.example.com
```

Webhook and Poster API addresses are always answered, whatever name they're called by. With the login on (and "Don't ask on my local network" off) the check isn't needed and is skipped.

### Reverse proxy IP

**Settings → Login and security → Reverse proxy IP (NPM, Traefik…)** is the IP address of your proxy as Simposter sees it, not your domain. On Unraid and other Docker setups that's usually the proxy container's IP on its Docker network (like `172.18.0.5`), or the server's LAN IP if the proxy uses host networking. Simposter only trusts forwarded addresses (`X-Forwarded-For`, `X-Real-IP`) and the proxy login header from these IPs, so nobody else can fake them. Your domain goes in **Public address** below.

### Public address

With the login on, enter the name people use to reach Simposter through your proxy (like `simposter.example.com`) under **Settings → Login and security → Public address**, and you don't need `ALLOWED_HOSTS` for it. You can paste a full address: `https://`, a port and a trailing `/` are dropped. A path, a user name, a wildcard, an IP address or anything that isn't a plain host name is refused. Up to 5 names, separated by commas.

- It only counts while the login is on. With the login off, use `ALLOWED_HOSTS` as above.
- Simposter answers to exactly that name, not to other names under the same domain.
- Changes sent from a page at that address are accepted even if your proxy doesn't pass the name on in `Host`, so you don't need `ALLOWED_ORIGINS` for it either.

## Headers on every response

- `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.
- SVG files are served with a sandboxing `Content-Security-Policy`, so a script inside one can't run.
- `FRAME_ANCESTORS` (optional) sets who may show Simposter in a frame. Unset, any page may, which dashboards like Homarr and Organizr rely on.
