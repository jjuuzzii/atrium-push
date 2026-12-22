# Atrium Push

Start this app, then open **Settings › Privacy** in Atrium and turn on notifications. There is nothing to configure here.

In your automations, use `notify.mobile_app_…` with the name of your iPhone as usual.

## If nothing arrives

- **Is the app running?** Its log should say "Ready - Atrium can now find this app in Home Assistant".
- **Nothing in the log after that?** Then Home Assistant has not sent anything yet. While Atrium is open, notifications go straight to it and do not appear here. To try it, close Atrium and send a message with the action `notify.mobile_app_...` of your iPhone. The log then says "Notification encrypted and passed on".
- **Atrium says that Atrium Push is not running:** start this app. Atrium notices within a minute.
- **The log says "Registration without a key":** turn notifications in Atrium off and on again.
- **The log says "Push relay not reachable":** Home Assistant has no internet connection right now, or the relay is down.
