# Atrium Push

Start this app, then open **Settings › Privacy** in Atrium and turn on notifications. There is nothing to configure here.

In your automations, use `notify.mobile_app_…` with the name of your iPhone as usual.

## If nothing arrives

- **Is the app running?** Its log should say "Ready - Atrium can now find this app in Home Assistant".
- **Atrium says that Atrium Push is not running:** start this app. Atrium notices within a minute.
- **The log says "Registration without a key":** turn notifications in Atrium off and on again.
- **The log says "Push relay not reachable":** Home Assistant has no internet connection right now, or the relay is down.
