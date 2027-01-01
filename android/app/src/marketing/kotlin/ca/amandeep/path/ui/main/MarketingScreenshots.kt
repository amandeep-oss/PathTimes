package ca.amandeep.path.ui.main

import android.content.res.Configuration
import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Devices
import androidx.compose.ui.tooling.preview.Preview
import com.android.tools.screenshot.PreviewTest

@Preview(name = "Day", device = Devices.PIXEL_9, locale = "en-rUS", uiMode = Configuration.UI_MODE_NIGHT_NO)
private annotation class Day

@Preview(name = "Night", device = Devices.PIXEL_9, locale = "en-rUS", uiMode = Configuration.UI_MODE_NIGHT_YES)
private annotation class Night

@PreviewTest
@Day
@Night
@Composable
private fun Arrivals() = ScreenFixture(alertsExpanded = null).Render()

@PreviewTest
@Day
@Composable
private fun Alerts() = ScreenFixture(alertsExpanded = true).Render()

@PreviewTest
@Night
@Composable
private fun ShortNames() = ScreenFixture(alertsExpanded = false, shortenNames = true).Render()
