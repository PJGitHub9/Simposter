"""The login page for the optional login (v2.2.0). A page of its own, so it works
before the app (and its settings calls) can load."""

LOGIN_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Log in · Simposter</title>
<link rel="icon" href="/favicon.svg">
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
         font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
         background: radial-gradient(circle at 20% 10%, #1e2a44 0, #0b1020 55%); color: #e6e9f2; }
  .card { width: min(380px, 92vw); background: rgba(20, 27, 45, .92); border: 1px solid #2a3553;
          border-radius: 16px; padding: 28px 26px 24px; box-shadow: 0 20px 60px rgba(0,0,0,.45); }
  h1 { margin: 0 0 4px; font-size: 22px; font-weight: 650; letter-spacing: .2px; }
  p.sub { margin: 0 0 20px; color: #9aa4bf; font-size: 14px; }
  label { display: block; font-size: 13px; color: #b6bfd6; margin: 14px 0 6px; }
  input { width: 100%; padding: 11px 12px; border-radius: 10px; border: 1px solid #33405f;
          background: #0f1629; color: #e6e9f2; font-size: 15px; outline: none; }
  input:focus { border-color: #6d8cff; box-shadow: 0 0 0 3px rgba(109,140,255,.25); }
  button { margin-top: 20px; width: 100%; padding: 11px; border: 0; border-radius: 10px;
           background: linear-gradient(135deg, #5b7cff, #8a5bff); color: white; font-size: 15px;
           font-weight: 600; cursor: pointer; }
  button[disabled] { opacity: .6; cursor: default; }
  .err { margin-top: 14px; color: #ff8a8a; font-size: 14px; min-height: 1.2em; }
</style>
</head>
<body>
<form class="card" id="f" autocomplete="on">
  <h1>Simposter</h1>
  <p class="sub">Log in to continue.</p>
  <label for="u">User name</label>
  <input id="u" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required autofocus>
  <label for="p">Password</label>
  <input id="p" name="password" type="password" autocomplete="current-password" required>
  <button id="b" type="submit">Log in</button>
  <div class="err" id="e" role="alert"></div>
</form>
<script>
(function () {
  var f = document.getElementById('f'), b = document.getElementById('b'), e = document.getElementById('e');
  function target() {
    var n = new URLSearchParams(location.search).get('next') || '/';
    // Only a page on this site, never another address.
    try {
      var u = new URL(n, location.origin);
      if (u.origin !== location.origin || n.charAt(0) !== '/') return '/';
      return u.href;  // the whole address: a path like //other.site alone would leave this site
    } catch (err) { return '/'; }
  }
  fetch('/api/auth/status', {credentials: 'same-origin'}).then(function (r) { return r.json(); }).then(function (s) {
    if (s && s.authenticated) location.replace(target());
  }).catch(function () {});
  f.addEventListener('submit', function (ev) {
    ev.preventDefault();
    b.disabled = true; e.textContent = '';
    fetch('/api/auth/login', {
      method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({username: document.getElementById('u').value, password: document.getElementById('p').value})
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { return {ok: r.ok, d: d}; });
    }).then(function (res) {
      if (res.ok) { location.replace(target()); return; }
      e.textContent = (res.d && res.d.detail) || 'Couldn\\'t log in.';
      b.disabled = false;
      document.getElementById('p').select();
    }).catch(function () { e.textContent = 'Couldn\\'t reach Simposter.'; b.disabled = false; });
  });
})();
</script>
</body>
</html>
"""
