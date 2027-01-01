# Privacy and background connections

Camoucat changes browser fingerprints for automation. It does not provide
anonymity, hide the network address used to reach a site, or prevent a site
from receiving information you submit. Browser settings and launcher telemetry
are separate controls.

## Media downloads now require opting in

The browser defaults disable automatic Gecko Media Plugin downloads, the
plugin provider, and encrypted media:

| Preference | Default |
|---|---|
| `media.gmp-manager.updateEnabled` | `false` |
| `media.gmp-provider.enabled` | `false` |
| `media.eme.enabled` | `false` |

These defaults are part of `browser/settings/camoucat.cfg`, so they also apply
when the application is opened directly, without a launcher. Explicit user
preferences override them. Existing profiles with those preferences set to
`true` keep their choices; this change does not remove installed components.

Earlier builds enabled media downloads to match stock Firefox's H.264 and
Widevine capabilities. On v159.0-beta.54, a fresh macOS arm64 profile made
requests for media metadata, OpenH264, and Widevine to Mozilla, Cisco, and
Google endpoints before a page requested media. An isolated synthetic-data
test recorded `aus5.mozilla.org`, `ciscobinary.openh264.org`,
`update.googleapis.com`, `edgedl.me.gvt1.com`, and `www.google.com`. Destinations
and fallback behavior can change. No synthetic name, email, or token was
observed in those requests. The privacy concern is the unsolicited connection
and its network/software metadata, not a demonstrated disclosure of form data.
See [issue #1335](https://github.com/daijro/camoucat/issues/1335).

**Compatibility cost:** DRM-protected streaming is disabled and
OpenH264-dependent functionality can be unavailable. Page-visible media
capabilities can differ from stock Firefox. Disabled components do not receive
background updates. This is an intentional privacy tradeoff, not a claim that
removing updates improves security.

To restore the previous media behavior, set all three preferences to `true`
in `about:config` and restart the application, or pass them at launch:

```python
from camoucat.sync_api import Camoucat

with Camoucat(firefox_user_prefs={
    "media.gmp-manager.updateEnabled": True,
    "media.gmp-provider.enabled": True,
    "media.eme.enabled": True,
}) as browser:
    page = browser.new_page()
    page.goto("about:blank")
```

Opting in permits media-component connections to the vendors. It does not
ensure that every DRM service supports Camoucat.

## Launcher telemetry is separate

Firefox's telemetry controls do not control reports made by the Python
launcher. Launcher reporting is implemented in
[camoucore](https://github.com/CamouBrowser/camoucore). Installed launcher
versions can have different defaults. [camoucore PR #165](https://github.com/CamouBrowser/camoucore/pull/165)
proposes making Camoucat Python reporting opt-in; an existing installation does
not acquire that change until its launcher is updated. To disable it explicitly:

```python
from camoucat.sync_api import Camoucat

with Camoucat(telemetry=False) as browser:
    page = browser.new_page()
    page.goto("about:blank")
```

`CAMOUCAT_TELEMETRY=0` also disables reporting. Opening the app directly does not
run the Python launcher. The aggregate-report payload and reporting transport
are documented by camoucore; a browser proxy setting should not be taken as a
guarantee that launcher-side connections use that proxy.

## What the checks establish

The background-traffic guard launches the executable with a fresh temporary
profile and a refusing local proxy. It supplies no media preferences: this
checks the defaults in the browser, which an automation driver's preferences
could otherwise mask. A control navigation must reach the proxy, and no other
request may arrive during the idle observation. Push is tested separately to
ensure a page can still request a subscription.

This is a finite HTTP-proxy test, not a complete audit of all protocols,
extensions, sites, or future background tasks. It does not establish historical
traffic or server-side retention. Safe Browsing and the built-in app updater
remain disabled in the current browser build; these media changes do not
restore them. Keep the browser current through official releases.
