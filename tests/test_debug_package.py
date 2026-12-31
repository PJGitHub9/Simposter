"""v2.2.0-beta.32: Debug package. A cleaned copy of the database plus the newest
logs in one .zip; no key, token, password, server address, IP, e-mail, username
or media folder survives, and the data a bug report needs stays."""
import json
import sqlite3
import time
import zipfile
from pathlib import Path

import _harness
from _harness import db
from fastapi.testclient import TestClient

from backend import debug_package as dp
from backend.config import settings

# Made-up values only.
PLEX_TOKEN = "plexTokenAbc123456789"
JF_KEY = "jellyfinKey0f9e8d7c6b5a"
SONARR_KEY = "sonarrKeyAAAA1111BBBB"
DISCORD = "https://discord.com/api/webhooks/123456789/discordTokenXYZ987"
APPRISE = "pover://userkey1234567@apptoken7654321"
LIST_TOKEN = "listAccessTokenQWERTY12345"
HOST = "media.example-home.net"


def _seed():
    with db.get_db() as conn:
        rows = {
            "mediaServers": json.dumps([
                {"id": "plex-1", "type": "plex", "name": "Plex", "url": f"https://{HOST}:32400", "token": PLEX_TOKEN},
                {"id": "jellyfin-ab12", "type": "jellyfin", "name": "Jellyfin", "url": "http://192.168.1.50:8096",
                 "apiKey": JF_KEY, "enabled": True},
                {"id": "silo-cd34", "type": "silo", "name": "Silo", "url": "http://silo.lan:3000", "apiKey": ""},
            ]),
            "arrInstances": json.dumps([{"id": "sonarr-1", "type": "sonarr", "name": "Sonarr",
                                         "url": "http://10.0.0.5:8989", "apiKey": SONARR_KEY}]),
            "notifications.discordWebhookUrl": json.dumps(DISCORD),
            "notifications.appriseUrls": json.dumps([APPRISE]),
            "notifications.discordEnabled": json.dumps(True),
            "seerr.url": json.dumps("http://seerr.local:5055"),
            "performance.concurrentRenders": json.dumps(4),
            "theme": json.dumps("dark"),
            "someFutureService.loginName": json.dumps("someone"),
            "libraryGroups": json.dumps([{"id": "group-movie-1", "name": "Movies", "mediaType": "movie",
                                          "members": [{"serverId": "plex-1", "libraryId": "1"}]}]),
        }
        for k, v in rows.items():
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.execute("CREATE TABLE IF NOT EXISTS list_source_auth (provider TEXT, data_json TEXT, updated_at TEXT)")
        conn.execute("INSERT INTO list_source_auth VALUES ('simkl', ?, '2026-12-29')",
                     (json.dumps({"access_token": LIST_TOKEN}),))
        conn.execute("CREATE TABLE IF NOT EXISTS debug_test_items (title TEXT, info TEXT, path TEXT, fingerprint TEXT)")
        conn.execute("INSERT INTO debug_test_items VALUES (?, ?, ?, ?)", (
            "The Example Movie (2020)",
            f"error HTTPSConnectionPool(host='{HOST}', port=32400) http://192.168.1.50:8096/Items?api_key={JF_KEY} "
            "mail me at someone@example.com, poster https://image.tmdb.org/t/p/original/abc.jpg?x=1",
            '["/mnt/user/media/Movies/The Example Movie (2020)/The Example Movie (2020).mkv"]',
            "ab" * 768,
        ))
        conn.commit()


def _logs():
    log_dir = Path(_harness.TMP) / "logs"
    log_dir.mkdir(exist_ok=True)
    for f in log_dir.iterdir():
        f.unlink()
    settings.LOG_DIR = str(log_dir)
    settings.LOG_FILE = str(log_dir / "simposter.log")
    (log_dir / "simposter.log").write_text(
        "2026-12-29 10:00:00,000 [INFO] [TEST] Testing Plex connection to "
        f"https://{HOST}:32400/?X-Plex-Token={PLEX_TOKEN}\n"
        f"2026-12-29 10:00:01,000 [ERROR] [JELLYFIN] [jellyfin-ab12] key {JF_KEY} on 192.168.1.50\n"
        "2026-12-29 10:00:02,000 [INFO] [MDBLIST] List https://mdblist.com/lists/someuser/xmas: 4 movies\n"
        "2026-12-29 10:00:03,000 [INFO] [PLEX] Sent poster to Plex: The Example Movie (2020)\n",
        encoding="utf-8")


def _build():
    out = Path(_harness.TMP) / "pkg"
    out.mkdir(exist_ok=True)
    return dp.build(db_path=Path(db.DB_PATH), out_dir=out)


def _contents(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        dbfile = Path(_harness.TMP) / "unzipped.db"
        dbfile.write_bytes(zf.read("simposter-cleaned.db"))
        logs = "".join(zf.read(n).decode() for n in names if n.startswith("logs/"))
        info = json.loads(zf.read("info.json"))
    return names, dbfile, logs, info


def _all_text(dbfile):
    conn = sqlite3.connect(str(dbfile))
    out = []
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')]
        for row in conn.execute(f'SELECT * FROM "{t}"'):
            out.extend(str(v) for v in row if isinstance(v, str))
    conn.close()
    return "\n".join(out)


def test_package_has_no_private_values():
    _seed()
    _logs()
    names, dbfile, logs, info = _contents(_build())
    assert "simposter-cleaned.db" in names and "README.txt" in names and "info.json" in names
    assert any(n.startswith("logs/") for n in names)
    text = _all_text(dbfile)
    for private in (PLEX_TOKEN, JF_KEY, SONARR_KEY, "discordTokenXYZ987", "userkey1234567", "apptoken7654321",
                    LIST_TOKEN, HOST, "192.168.1.50", "10.0.0.5", "silo.lan", "seerr.local", "someone@example.com",
                    "/mnt/user/media", "someone", "someuser"):
        assert private not in text, private
        assert private not in logs, private
    assert info["cleaned"]["blanked_after_check"] == []


def test_package_keeps_what_a_bug_report_needs():
    _seed()
    _logs()
    _names, dbfile, logs, info = _contents(_build())
    conn = sqlite3.connect(str(dbfile))
    settings_rows = dict(conn.execute("SELECT key, value FROM settings"))
    servers = json.loads(settings_rows["mediaServers"])
    assert [s["id"] for s in servers] == ["plex-1", "jellyfin-ab12", "silo-cd34"]
    assert servers[1]["url"] == "[removed]" and servers[1]["apiKey"] == "[removed]" and servers[1]["enabled"] is True
    assert servers[2]["apiKey"] == ""  # an empty key shows it isn't set
    assert json.loads(settings_rows["performance.concurrentRenders"]) == 4
    assert json.loads(settings_rows["theme"]) == "dark"
    assert json.loads(settings_rows["notifications.discordEnabled"]) is True
    # Not on the allow-list: removed by default.
    assert json.loads(settings_rows["someFutureService.loginName"]) == "[removed]"
    assert json.loads(settings_rows["libraryGroups"])[0]["members"][0]["serverId"] == "plex-1"
    title, info_text, path, fp = conn.execute("SELECT * FROM debug_test_items").fetchone()
    assert title == "The Example Movie (2020)"
    assert "https://image.tmdb.org/t/p/original/abc.jpg" in info_text and "?x=1" not in info_text
    assert path.endswith("The Example Movie (2020).mkv\"]") and "[folder]" in path
    assert "The Example Movie (2020)" in logs and "mdblist.com/lists/[user]/xmas" in logs
    assert info["tables"] and info["simposter_version"]


def test_empty_columns_and_list_signins():
    _seed()
    _logs()
    with db.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS poster_fingerprints (server_id TEXT, rating_key TEXT, "
                     "asset_type TEXT, fingerprint TEXT NOT NULL)")
        conn.execute("INSERT INTO poster_fingerprints (server_id, rating_key, asset_type, fingerprint) "
                     "VALUES ('plex-1', '1', 'poster', ?)", ("cd" * 768,))
        conn.commit()
    _names, dbfile, _logs_text, _info = _contents(_build())
    conn = sqlite3.connect(str(dbfile))
    assert conn.execute("SELECT fingerprint FROM poster_fingerprints").fetchone()[0] == ""
    assert conn.execute("SELECT data_json FROM list_source_auth").fetchone()[0] == "{}"


def test_cleaner_patterns():
    c = dp.Cleaner(secrets=["verySecretValue123"], hosts=["nas.example.org"], names=["pjtester"])
    s = c.text("GET http://nas.example.org:8080/x?apikey=verySecretValue123 by pjtester at 12:30:45,123 "
               "from fe80::1ff:fe23:4567:890a and 172.17.0.1; see https://github.com/x/y?token=abc")
    assert "nas.example.org" not in s and "verySecretValue123" not in s and "pjtester" not in s
    assert "fe80::1ff" not in s and "172.17.0.1" not in s
    assert "12:30:45,123" in s  # a clock time isn't an address
    assert "https://github.com/x/y" in s and "token=abc" not in s
    assert c.text("C:\\\\Users\\\\me\\\\Movies\\\\Film (2020).mkv") == "[folder]/Film (2020).mkv"


def test_search_patterns_are_not_folders():
    # A MediaInfo overlay's file name rules came out as "(?i)[folder]/b".
    c = dp.Cleaner()
    for rule in (r"(?i)\bDV\b(?!.*HDR)", r"(?i)\bTrueHD[ .]Atmos[ .][57]\.1\b", r"\{(edition-)Special[^}]*\}",
                 r"(?i:\bCAM\b)", r"S\d+E\d+", r"(?!.*(\bDV\b))(?=.*\bHDR10\b)", r"\d{4}\.\w+", r"\b(HDTS|TS)\b"):
        for text in (json.dumps({"value": rule}), json.dumps({"o": json.dumps({"value": rule})})):
            assert c.text(text) == text, (text, c.text(text))
    for f in Path(dp.__file__).parent.glob("starter_overlays/*.json"):
        text = json.dumps(json.loads(f.read_text(encoding="utf-8")))
        assert "[folder]" not in c.text(text), f.name
    # Real paths still go, in plain text, in JSON and in JSON inside JSON.
    for path in (r"\\nas\films\Film (2020).mkv", r"\\backup\data\Film (2020).mkv", r"D:\films\Film (2020).mkv"):
        for text in (path, json.dumps([path]), json.dumps([json.dumps([path])]), json.dumps([r"\bDV\b", path]),
                     json.dumps(["saved to\n" + path]), "copied " + path):
            out = c.text(text)
            assert "films" not in out and "nas" not in out and "backup" not in out and "Film (2020).mkv" in out, (text, out)


def test_denied_keys():
    for k in ("apiKey", "url", "token", "webhookSecret", "discordWebhookUrl", "clientId", "username", "pin",
              "posterApi.key", "appriseUrls", "trustedProxies"):
        assert dp.denied_key(k), k
    for k in ("name", "id", "libraryId", "serverId", "enabled", "autoGeneratePresetId", "webhookAutoLabels",
              "mediaType", "tagTitles"):
        assert not dp.denied_key(k), k


def test_api_makes_and_downloads_the_package():
    _seed()
    _logs()
    from backend.main import app
    import os
    os.environ["SIMPOSTER_AUTH"] = "off"
    client = TestClient(app)
    r = client.post("/api/logs/debug-package")
    assert r.status_code == 200, r.text
    for _ in range(200):
        st = client.get("/api/logs/debug-package").json()
        if st["state"] != "working":
            break
        time.sleep(0.1)
    assert st["state"] == "ready", st
    assert "path" not in st
    r = client.get("/api/logs/debug-package/download")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    os.environ.pop("SIMPOSTER_AUTH", None)


if __name__ == "__main__":
    _harness.run([test_package_has_no_private_values, test_package_keeps_what_a_bug_report_needs,
                  test_empty_columns_and_list_signins, test_cleaner_patterns, test_search_patterns_are_not_folders, test_denied_keys,
                  test_api_makes_and_downloads_the_package])
