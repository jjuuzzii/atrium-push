# Atrium Push

Verschlüsselte Mitteilungen aus Home Assistant für die iPhone-App [Atrium](https://meinepferde.app/atrium/).

> **Noch im Aufbau:** Die App lässt sich schon installieren. Mitteilungen kommen erst an, wenn eine Fassung von
> Atrium erschienen ist, die sie unterstützt.

Atrium braucht diese App nur für Mitteilungen bei geschlossener App. Für alles andere spricht Atrium direkt mit deinem
Home Assistant.

## Installieren

1. Repository hinzufügen:

   [![Repository in Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjjuuzzii%2Fatrium-push)

   Oder von Hand: im App-Store von Home Assistant oben rechts „Repositories“ öffnen und
   `https://github.com/jjuuzzii/atrium-push` eintragen.
2. **Atrium Push** installieren und starten. Einzustellen gibt es nichts.
3. In Atrium unter **Einstellungen › Mitteilungen** die Mitteilungen einschalten.

Voraussetzung ist Home Assistant OS, denn nur dort gibt es Apps (früher „Add-ons“).

## Wer was sieht

Apple stellt Mitteilungen nur zu, wenn sie vom Anbieter der App kommen. Deshalb führt der Weg über den Push-Dienst von
Atrium. Diese App verschlüsselt jede Mitteilung vorher bei dir zu Hause, und nur dein iPhone kann sie öffnen.

| | Push-Dienst | Apple |
|---|---|---|
| Titel, Text und Beilagen | nein | nein |
| Welches Gerät, wann und ungefähr wie lang | ja | ja |
| Ob eine Mitteilung eine frühere ersetzt | ja | ja |
| IP-Adresse deines Anschlusses | ja | nicht von hier |

Die App speichert nichts und schreibt keine Texte ins Protokoll. Das genaue Format steht in
[PROTOKOLL.md](PROTOKOLL.md).

## In short (English)

End-to-end encrypted push notifications from Home Assistant to the Atrium iPhone app. Add this repository to the app
store of Home Assistant, install and start **Atrium Push**, then turn on notifications in Atrium. Messages are encrypted
in your home; neither the push relay nor Apple can read them. Still in progress: a supporting version of Atrium has not
been released yet.
