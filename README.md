<span><picture><img src="android/images/play_store_512_rounded.webp" width="256" alt="Logo icon"/></picture> &nbsp;&nbsp;
<a href='https://play.google.com/store/apps/details?id=ca.amandeep.path&pcampaignid=pcampaignidMKT-Other-global-all-co-prtnr-py-PartBadge-Mar2515-1'><img alt='Get it on Google Play' src='android/images/play_store_qr_code.webp' height="256"/></a> &nbsp;

# Under The Hudson
An Android app for riding [the PATH](https://en.wikipedia.org/wiki/PATH_(rail_system)) that shows the next arrivals for trains at every station.

Some features of the app:
* Modern design, more visually pleasing than the official app.
* Real-time display of upcoming trains at every PATH station.
* Utilizes authentic color-coding and styling, mirroring PATH signage and train visuals for a familiar experience to both new and seasoned commuters.
* Arranges listings based on proximity, eliminating the need for scrolling.
* Optional filtering to exclusively view trains bound for NYC when in NJ, or vice versa, so you only see the trains you actually care about.
* Flexibility in display naming, from concise "WTC" to expanded "World Trade Center," accommodating varied levels of local familiarity.
* Functioning countdowns during WiFi/data signal loss, referencing the most recent data.
* Presents comprehensive PATH alerts, intelligently grouped to provide an up-to-date status overview for each incident and train line.
* Show PATH alerts specific to each line when seeing a train's ETA, so you know right away if your train is delayed.

## Development
[![Build with Gradle](https://github.com/amandeep-oss/PathTimes/actions/workflows/gradle.yml/badge.svg)](https://github.com/amandeep-oss/PathTimes/actions/workflows/gradle.yml)

The Android app fetches arrivals and alerts directly from PATH. For optional AI summaries, it sends alert text to the [Google Cloud backend](serverless/gcp-path-summarize-alerts/README.md).

Android app built with:
* 100% Kotlin
* UI in 100% [Jetpack Compose](https://developer.android.com/jetpack/compose)
* [Kotlin Flow](https://kotlinlang.org/docs/flow.html)
* [Android ViewModels](https://developer.android.com/topic/libraries/architecture/viewmodel)
* Marketing images with [App Store Screenshot Tools](https://github.com/amandeepg/AppStoreMarketingScreenshotsTools)

### Build and test

Use JDK 25 and Android SDK 37.2. The app runs without Firebase for local
development. Place the project’s `google-services.json` in `android/app/` to
enable Firebase integration.

```sh
cd android
./gradlew build
```

### Marketing screenshots

Start Docker and build the shared image in the sibling
`AppStoreMarketingScreenshotsTools` checkout with `./docker/build-image.sh`.
Set `MARKETING_TOOLS_REPO_DIR` if the checkout is elsewhere. From the PathTimes
repository root, run the following command to generate all four PNG and WebP pairs.

```sh
./scripts/generate_marketing_screenshots.sh --webp
```

Edit [captions and layouts](android/images/frames/marketing_jobs.yaml) and
[Pixel 9 previews](android/app/src/marketing/kotlin/ca/amandeep/path/ui/main/MarketingScreenshots.kt).
The runner clears temporary marketing references and replaces the contents
of [the export directory](android/images/frames/output/) after successful rendering.
Keep WebPs in Git. PNGs are local Play Store exports. Omitting `--webp` replaces
the set with PNGs only.

## Screenshots
<a href="android/images/frames/output/01-arrivals.webp"><img src="android/images/frames/output/01-arrivals.webp" alt="Live PATH arrivals" width="45%"/></a>
<a href="android/images/frames/output/02-alerts.webp"><img src="android/images/frames/output/02-alerts.webp" alt="Alerts by train line" width="45%"/></a>

<a href="android/images/frames/output/03-themes.webp"><img src="android/images/frames/output/03-themes.webp" alt="Light and dark themes" width="45%"/></a>
<a href="android/images/frames/output/04-short-names.webp"><img src="android/images/frames/output/04-short-names.webp" alt="Abbreviated station names" width="45%"/></a>
