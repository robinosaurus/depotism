# Depotism for Android

Shows which platform a train will probably use, without signal. People tick the stations they use, and each
station's file from [`station-downloads/`](../station-downloads/) is kept on the phone. It's written in Flutter.

| File | What it does |
| --- | --- |
| `lib/main.dart` | starts the app, and the daily update in the background |
| `lib/downloads.dart` | the address of the downloads, and fetching them |
| `lib/store.dart` | the stations on the phone, and keeping them up to date |
| `lib/trains.dart` | every query on a station's file |
| `lib/wording.dart` | the platform, length and words for each stop |
| `lib/stations.dart` | the station list and its search |
| `lib/look.dart` | the website's colours, type and platform sign |
| `lib/home.dart`, `choose.dart`, `board.dart`, `train_page.dart`, `about.dart` | the screens |

## Run and test

You need Flutter 3.50 or later and the Android SDK.

    flutter test
    flutter run

The wording must match the website's. After changing it in `site/pages.py`, run `python3 tool/wording_cases.py`,
then change `lib/wording.dart` until `flutter test` passes.

## Where it downloads from

`https://depotism.com/downloads/`, set in `lib/downloads.dart`. To use another server:

    flutter build apk --dart-define=DEPOTISM_DOWNLOADS=https://example.com/downloads/

To try it with no server, copy a folder of downloads, `index.json` and `files/`, into `assets/sample/` and use
`--dart-define=DEPOTISM_DOWNLOADS=sample`. Those files aren't committed. Take them out again before a real
build, or they'll be packed into it.

## Sign a release

Android only installs an update that is signed with the same key as the version before, so keep the key safe.
`android/key.properties`, which is never committed, has four lines: `storeFile`, `storePassword`, `keyAlias` and `keyPassword`.
Raise `version` in `pubspec.yaml` for each release, then:

    flutter build apk --release --target-platform android-arm64

## Things to know

- `assets/stations.json` is the station list, busiest first, so search works before any download. It's made from NaPTAN,
  under the Open Government Licence v3.0.
- The website's typeface is in `assets/fonts` as fixed weights, because Flutter can't read the website's files.
- A station's file is replaced only once the new one is downloaded and checked. Unticking one deletes its file the next time the app starts.
