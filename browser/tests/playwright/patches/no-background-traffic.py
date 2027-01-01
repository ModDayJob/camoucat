"""
An idle browser sends nothing, and Push connects only when a page subscribes.

Firefox's background services (Remote Settings, Push, connectivity and captive
portal probes, Safe Browsing, region lookup, new tab feeds) make requests no
page asked for, seen by whoever runs the proxy. A page cannot see them, so
Camoucat makes none. Every connection goes through a logging proxy here, set by
prefs so that services outside a browser context take it too.

The idle check starts the executable directly in a fresh profile. Launchers
and Playwright can override media prefs, masking the defaults shipped in the
browser. Only proxy preferences are supplied for this part of the check.

What PASS means:
    * the proxy works: a navigation reaches it, so silence means something;
    * a fresh profile with shipped media defaults sends nothing else;
    * pushManager.subscribe() still opens a connection to the push server, so
      Push is on demand rather than off.

    python browser/tests/playwright/patches/no-background-traffic.py
"""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import PushSite, RefusingProxy, resolve_binary, subscribe_to_push, wait_for_push  # noqa: E402

# A build without the fix shows every background service named above within this
# long on a fresh profile.
IDLE_SECONDS = 60
CONTROL_HOST = "control.camoucat.test"
PUSH_HOST = "push.camoucat.test"
SUBSCRIBE_SECONDS = 20


def launch(proxy: RefusingProxy, **prefs):
    from camoucat.sync_api import Camoucat

    port = proxy.server_address[1]
    return Camoucat(
        headless=True,
        os="linux",
        executable_path=str(resolve_binary()),
        i_know_what_im_doing=True,
        firefox_user_prefs={
            "network.proxy.type": 1,
            "network.proxy.http": "127.0.0.1",
            "network.proxy.http_port": port,
            "network.proxy.ssl": "127.0.0.1",
            "network.proxy.ssl_port": port,
            **prefs,
        },
    )


def main() -> int:
    proxy = RefusingProxy()
    with tempfile.TemporaryDirectory(prefix="camoucat-background-") as directory:
        profile = Path(directory)
        port = proxy.server_address[1]
        prefs = {
            "network.proxy.type": 1,
            "network.proxy.http": "127.0.0.1",
            "network.proxy.http_port": port,
            "network.proxy.ssl": "127.0.0.1",
            "network.proxy.ssl_port": port,
        }
        (profile / "user.js").write_text("\n".join(
            f"user_pref({json.dumps(key)}, {json.dumps(value)});"
            for key, value in prefs.items()
        ))
        with (profile / "browser.log").open("w+") as log:
            process = subprocess.Popen([
                str(resolve_binary()), "-headless", "-no-remote",
                "-profile", str(profile), f"http://{CONTROL_HOST}/",
            ], stdout=log, stderr=subprocess.STDOUT)
            try:
                time.sleep(IDLE_SECONDS)
                if process.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(f"browser exited during idle check: {log.read()}")
                idle = [seen for seen in proxy.seen if CONTROL_HOST not in seen]
                control = [seen for seen in proxy.seen if CONTROL_HOST in seen]
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    site = PushSite()
    proxy.seen.clear()
    with launch(proxy, **{"dom.push.serverURL": f"wss://{PUSH_HOST}/"}) as browser:
        context = browser.new_context()
        context.grant_permissions(["notifications"])
        page = context.new_page()
        page.goto(site.url)
        wait_for_push(page)
        before_subscribe = [seen for seen in proxy.seen if PUSH_HOST in seen]
        subscribe_to_push(page)
        deadline = time.monotonic() + SUBSCRIBE_SECONDS
        while time.monotonic() < deadline and not any(PUSH_HOST in seen for seen in proxy.seen):
            time.sleep(0.2)
        after_subscribe = [seen for seen in proxy.seen if PUSH_HOST in seen]

    checks = [
        ("the proxy sees a navigation", bool(control), control),
        (f"idle for {IDLE_SECONDS} s: no request", not idle, idle),
        ("no push connection before a page subscribes", not before_subscribe, before_subscribe),
        ("a subscription connects to the push server", bool(after_subscribe), after_subscribe),
    ]
    passed = True
    for label, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
