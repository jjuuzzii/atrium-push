# Atrium Push

**Notifications from your Home Assistant to your iPhone that nobody else can read.**

Atrium Push is a small app for Home Assistant. It belongs to [Atrium](https://meinepferde.app/atrium/), the iPhone app
for Home Assistant, and delivers notifications while Atrium is closed.

> **Coming soon:** you can already install this app. It starts working with Atrium 1.1, which is not released yet.

## Your privacy

🔒 **Locked at home.** Every notification is encrypted on your own Home Assistant, before it leaves your house.

📱 **Opened only on your iPhone.** Only your iPhone has the key. We cannot read your notifications, and neither can
Apple.

🗑️ **Nothing is kept.** This app stores nothing and never writes your messages to its log.

👀 **Open for everyone to check.** All of the code that handles your messages at home is in this repository.

✋ **Only if you want it.** Atrium works without this app and without any server of ours. Nothing is sent until you turn
on notifications in Atrium.

### Why is a server involved at all?

Apple only delivers notifications that come from the maker of an app. So your locked message takes this route:

```text
Your Home Assistant  →  Atrium relay  →  Apple  →  Your iPhone
     🔒 locks it         passes it on    delivers it   🔑 opens it
```

The relay and Apple only see that a locked message is on its way: for which device, when, and roughly how long it is.
The relay also sees the internet address it came from, as every server does.

## Install

1. Add this repository to Home Assistant:

   [![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjjuuzzii%2Fatrium-push)

2. Install **Atrium Push** and start it. There is nothing to configure.
3. In Atrium, open **Settings › Privacy** and turn on notifications.

If the button does not work, open the app store in Home Assistant, choose **Repositories** at the top right and add
`https://github.com/jjuuzzii/atrium-push`.

You need Home Assistant OS, because only it can run apps (formerly called add-ons), and Atrium 1.1 or newer.

## For developers

The exact format, including an example to check your own implementation against, is in [PROTOCOL.md](PROTOCOL.md).
