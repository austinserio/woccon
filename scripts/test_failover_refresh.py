#!/usr/bin/env python3
"""Runs deploy/uic/refresh_failover_copy.sh with stand-ins for docker, curl and the checker. Nothing is deployed.

It must use the running app's own files even when the installed ones are old, and every kind of
failure must be recorded for the monitor (the '_check' row behind /__failover/status).
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "deploy/uic/refresh_failover_copy.sh"
DOCKER = r'''#!/bin/bash
# docker stand-in: $BOX is the app container's file system, $DB the database behind the status page.
echo "$*" >>"$BOX/../calls"
case "$1" in
  inspect) echo wocconwaker:test ;;
  cp) from="${2/#*:/$BOX}"; to="${3/#*:/$BOX}"; cp -R "$from" "$to" ;;
  exec)
    shift; while [ "$1" = -e ]; do shift 2; done; shift
    case "$1" in
      rm) shift 2; for f in "$@"; do rm -rf "$BOX$f"; done ;;
      python) [ -z "$EXPORT_FAILS" ] || { echo "AttributeError: boom"; exit 1; }
              cat "$BOX$2" >"$BOX/../exporter_used"
              mkdir -p "$BOX/tmp/woccon-copy/assets/_copy"
              echo "{\"counts\": {\"lexicon\": ${ENTRIES:-562}}}" >"$BOX/tmp/woccon-copy/assets/_copy/built.json"
              echo "DROP TABLE IF EXISTS fixed; CREATE TABLE fixed (k TEXT PRIMARY KEY, json TEXT NOT NULL);" >"$BOX/tmp/woccon-copy/data.sql" ;;
      printenv) echo model-a ;;
    esac ;;
  run)
    dir=$(echo "$*" | sed 's/.* -v \([^ ]*\):\/w .*/\1/'); [ -f "$dir/wrangler.toml" ] || exit 1
    case "$*" in
      *"--file "*) f=$(echo "$*" | sed 's/.*--file \([^ ]*\).*/\1/'); [ "$f" = "$D1_FAILS" ] && exit 1; sqlite3 "$DB" <"$dir/$f" ;;
      *" deploy") [ -z "$DEPLOY_FAILS" ] || exit 1; cp "$dir/bot.js" "$BOX/../bot_deployed" ;;
    esac ;;
esac
'''
CHECKER = "import os, sys\nprint('checked 3 requests: %s' % ('2 same, 1 different' if os.environ.get('DIFFERENT') else '3 same, 0 different'))\nsys.exit(bool(os.environ.get('DIFFERENT')))\n"


def world(tmp, app_script=None):
    """An app image with new files, and an installed folder with old ones."""
    for base, mark in ((tmp / "box/app", "new"), (tmp / "opt/failover", "old")):
        for d in ("cloudflare", "scripts", "deploy/uic"):
            (base / d).mkdir(parents=True)
        (base / "cloudflare/bot.js").write_text(mark)
        (base / "cloudflare/wrangler.toml").write_text('FOUNDRY_DEPLOYMENT = "model-a"\n')
        (base / "scripts/export_public_copy.py").write_text(mark)
        (base / "scripts/check_public_copy.py").write_text(CHECKER)
        shutil.copy(ROOT / SCRIPT, base / SCRIPT)
    if app_script is not None:
        (tmp / "box/app" / SCRIPT).write_text(app_script)
    (tmp / "box/tmp").mkdir()
    (tmp / "opt/secrets").mkdir()
    (tmp / "opt/secrets/failover-refresh.env").write_text("X=1\n")
    (tmp / "bin").mkdir()
    for name, text in (("docker", DOCKER), ("curl", '#!/bin/bash\n[ -z "$APP_DOWN" ]\n')):
        (tmp / "bin" / name).write_text(text)
        (tmp / "bin" / name).chmod(0o755)


def run(tmp, **env):
    e = {**os.environ, "PATH": f"{tmp}/bin:{os.environ['PATH']}", "BOX": f"{tmp}/box", "DB": f"{tmp}/d1.db",
         "WOCCON_APP_DIR": f"{tmp}/opt", "WOCCON_FAILOVER_WORK": f"{tmp}/work", "WOCCON_FAILOVER_LOG": f"{tmp}/log",
         "WOCCON_FAILOVER_SETTLE": "0", **env}
    e.pop("WOCCON_REFRESH_FROM_APP", None)
    r = subprocess.run(["/bin/bash", f"{tmp}/opt/failover/{SCRIPT}"], env=e, capture_output=True, text=True, timeout=60)
    with sqlite3.connect(tmp / "d1.db") as db:
        try:
            row = db.execute("SELECT json FROM fixed WHERE k = '_check'").fetchone()
        except sqlite3.OperationalError:
            row = None
    return r.returncode, json.loads(row[0]) if row else None, r.stdout + r.stderr


def case(name, want_ok, want_text, app_script=None, before=None, **env):
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t).resolve()
        world(tmp, app_script)
        if before:
            before(tmp)
        code, check, out = run(tmp, **env)
        assert check, f"{name}: nothing recorded\n{out}"
        assert check["ok"] is want_ok and re.search(want_text, check["summary"]), f"{name}: {check}\n{out}"
        assert (code == 0) is (want_ok or "DIFFERENT" in env), f"{name}: exit {code}\n{out}"
        assert str(tmp) not in check["summary"] and "http" not in check["summary"], f"{name}: {check}"
        if want_ok:
            assert (tmp / "exporter_used").read_text() == "new" and (tmp / "bot_deployed").read_text() == "new", name
            assert out.count("using the files of wocconwaker:test") == 1, out
        print("ok", name)


def main():
    here = (ROOT / SCRIPT).read_text()
    case("good night, old installed files", True, "3 same")
    case("an app with the older script still works", True, "3 same", app_script="#!/bin/bash\necho old script; exit 1\n")
    case("the app's own script takes over", False, "from the app", before=None,
         app_script=here.replace('# From here on,', 'fail "from the app"\n# From here on,'))
    case("the copy differs from the site", False, "1 different", DIFFERENT="1")
    case("the export crashes", False, "nightly refresh failed: export failed$", EXPORT_FAILS="1")
    case("the app is down", False, "isn't healthy", APP_DOWN="1")
    case("the database import fails", False, "D1 import failed$", D1_FAILS="data.sql")
    case("the deploy fails", False, "wrangler deploy failed$", DEPLOY_FAILS="1")
    case("an empty copy is refused", False, "no dictionary entries", ENTRIES="0")
    case("a file is missing from the app", False, "has no scripts/export_public_copy.py",
         before=lambda t: (t / "box/app/scripts/export_public_copy.py").unlink())
    case("it stops in a way nobody planned for", False, "stopped unexpectedly",
         before=lambda t: (t / "box/app/cloudflare/bot.js").unlink())
    with tempfile.TemporaryDirectory() as t:       # a failed night, then a good one, clears the warning
        tmp = Path(t).resolve()
        world(tmp)
        assert run(tmp, EXPORT_FAILS="1")[1]["ok"] is False and run(tmp)[1]["ok"] is True
        code, check, out = run(tmp, ENTRIES="10")
        assert code and "last good one 562" in check["summary"], out
        print("ok a good night clears the warning, and a much smaller copy is refused")


if __name__ == "__main__":
    main()
