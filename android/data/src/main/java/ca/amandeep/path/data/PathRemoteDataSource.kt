package ca.amandeep.path.data

import androidx.compose.runtime.Immutable
import ca.amandeep.path.data.AlertData.Grouped.Title.Companion.toTitle
import ca.amandeep.path.data.AlertDatas.Companion.getGroupedAlerts
import ca.amandeep.path.data.AlertDatas.Companion.toAlertDatas
import ca.amandeep.path.data.model.AlertContainer
import ca.amandeep.path.data.model.Route
import ca.amandeep.path.data.model.StationName
import ca.amandeep.path.data.model.UpcomingTrains
import com.github.ajalt.timberkt.Timber.d
import kotlinx.collections.immutable.ImmutableList
import kotlinx.collections.immutable.persistentListOf
import kotlinx.collections.immutable.toImmutableList
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext
import org.jsoup.Jsoup
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

class PathRemoteDataSource(
    private val pathRestApi: PathOfficialRestApiService,
    private val alertsApi: PathAlertsApiService,
    private val ioDispatcher: CoroutineDispatcher,
    private val alertParser: AlertParser,
) {
    suspend fun getAlerts(): AlertDatas =
        withContext(ioDispatcher) {
            d { "getAlerts" }
            alertParser.parse(alertsApi.getAlerts())
        }

    suspend fun getArrivals(): Map<StationName, List<UpcomingTrains>> =
        withContext(ioDispatcher) {
            d { "getArrivals" }
            pathRestApi
                .getArrivals()
                .stations
                .associate { it.name to it.upcomingTrains }
        }
}

class AlertParser {
    fun parse(container: AlertContainer): AlertDatas {
        val noAlerts = NO_ALERTS_HTML_TEXT in container.content.orEmpty()
        val alerts = try {
            val document = Jsoup.parse(container.content?.replace("&quot", "").orEmpty())
            document
                .select(".stationName")
                .map { it.text() }
                .zip(document.select(".alertText").map { it.text() })
                .toAlertDatas()
        } catch (_: Exception) {
            emptyList()
        }
        return AlertDatas(
            hasError = !noAlerts && alerts.isEmpty(),
            alerts = alerts.getGroupedAlerts(),
        )
    }

    companion object {
        private const val NO_ALERTS_HTML_TEXT = "There are no active PATHAlerts at this time"
    }
}

data class AlertDatas(val alerts: ImmutableList<AlertData> = persistentListOf(), val hasError: Boolean = false) {
    val size = alerts.size

    fun isEmpty() = alerts.isEmpty()

    companion object {
        private val DATE_FORMATTER = SimpleDateFormat("MM/dd/yyyy hh:mm a", Locale.US).apply {
            timeZone = TimeZone.getTimeZone("America/New_York")
        }
        private val TIME_PREFIX_REGEX = Regex("^\\d{1,2}[: ]\\d{1,2} ?[apAP][mM][: ]?", RegexOption.IGNORE_CASE)
        private val UPDATE_IN_MINS_REGEX = Regex("Update in \\d{1,2}( )?m(ins)?\\.")
        private val APOLOGIZE_REGEX =
            Regex("We (apologize|regret) (for )?(the|this|any)?( )?(inconvenience)( )?(this )?(may )?(have|has)?( )?(caused)?(.*\\.)")

        fun Iterable<Pair<String, String>>.toAlertDatas(): ImmutableList<AlertData.Single> = this
            .filter {
                "satisfaction survey" !in it.second.lowercase()
            }.map {
                val date = try {
                    DATE_FORMATTER.parse(it.first.trim())
                } catch (_: Exception) {
                    null
                }
                AlertData.Single(
                    text = it.second
                        .removeUnnecessaryText()
                        .addPeriod()
                        .trim(),
                    date = date,
                    source = it.second.trim(),
                )
            }.sortedBy { it.date }
            .reversed()
            .fold(mutableListOf<AlertData.Single>()) { seen, alert ->
                // Keep repeated status reports with distinct publication times, but collapse rapid reposts.
                val duplicate = seen.firstOrNull { it.text == alert.text }
                val time = alert.date?.time
                val previous = duplicate?.date?.time
                if (duplicate == null || (
                        time != null && previous != null && previous - time > 5 * 60_000L &&
                            alert.toTitle() is AlertData.Grouped.Title.RouteTitle
                    )
                ) {
                    seen.add(alert)
                }
                seen
            }.toImmutableList()

        fun Iterable<AlertData.Single>.getGroupedAlerts(): ImmutableList<AlertData> = this
            .incidentGroups()
            .map { group ->
                val title = group.first().toTitle()
                if (group.size == 1 && title !is AlertData.Grouped.Title.RouteTitle) {
                    group.single().copy(source = null)
                } else {
                    val alertsWithBlanks = group.mapIndexed { index, alert ->
                        val newText = alert.text
                            ?.dropBefore(".")
                            ?.let {
                                when (index) {
                                    0 -> it
                                    else -> it.replace(UPDATE_IN_MINS_REGEX, "")
                                }
                            }?.trim()
                            ?.takeIf { it.any { char -> char.isLetter() } }
                            .orEmpty()
                        alert.copy(text = newText, source = null)
                    }
                    val alerts = alertsWithBlanks.mapIndexed { index, alert ->
                        if (alert.text.isNullOrBlank() && index != 0) {
                            alert.copy(
                                text = group[index]
                                    .toTitle()
                                    ?.text
                                    ?.capitalize()
                                    ?.addPeriod(),
                            )
                        } else {
                            alert.copy(text = alert.text?.capitalize()?.addPeriod())
                        }
                    }
                    AlertData.GroupedRaw(
                        title = title,
                        originals = group.map { AlertData.Single(it.source ?: it.text, it.date) }.toImmutableList(),
                        main = alerts.first(),
                        history = alerts.drop(1).sortedByDescending { it.date }.toImmutableList(),
                    )
                }
            }.toImmutableList()

        private fun AlertData.Single.toTitle(): AlertData.Grouped.Title? =
            text?.getBefore(".")?.toTitle()

        private fun String.removeUnnecessaryText(): String = this
            .trim()
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .replaceFirst(TIME_PREFIX_REGEX, "")
            .replace("An update will be issued in approx.", "Update in")
            .replace("An update will be issued in approx", "Update in")
            .replace("An update will be issued w/in approx", "Update in")
            .replace("Next update will be issued w/in approx", "Update in")
            .replace("Next update w/in", "Update in")
            .replace("mins.", "  mins.")
            .replace(APOLOGIZE_REGEX, "")
            .remove("PATHAlert:")
            .remove("PATHAlert Update:")
            .remove("PATHAlert Final Update:")
            .remove("Final Update:")
            .remove("Update:")
            .remove("Real-Time Train Departures on: - RidePATH app: - PATH website:")
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .remove("  ")
            .replace("..", ".")
            .replace("..", ".")
            .trim()

        private fun String.remove(str: String): String = replace(str, "")
    }
}

private fun String.isElevator() = contains("elevator", ignoreCase = true)

@Immutable
sealed interface AlertData {
    val isElevator: Boolean

    @Immutable
    data class Single(val text: String?, val date: Date?, val source: String? = null) : AlertData {
        override val isElevator: Boolean = text?.isElevator() == true
    }

    @Immutable
    abstract class Grouped : AlertData {
        abstract val title: Title?
        abstract val main: Single
        abstract val history: ImmutableList<Single>

        @Immutable
        sealed interface Title {
            val text: String?

            @Immutable
            data class RouteTitle(val routes: ImmutableList<Route>, override val text: String?) : Title

            @Immutable
            data class StationTitle(val stations: ImmutableList<StationName>, override val text: String?) : Title

            @Immutable
            data class FreeformTitle(override val text: String?) : Title

            companion object {
                private val ROUTE_STRINGS = listOf(
                    "JSQ-33 via HOB" to Route.JSQ_33_HOB,
                    "33-JSQ via HOB" to Route.JSQ_33_HOB,
                    "HOB-33" to Route.HOB_33,
                    "33-HOB" to Route.HOB_33,
                    "JSQ-33" to Route.JSQ_33,
                    "33-JSQ" to Route.JSQ_33,
                    "NWK-WTC" to Route.NWK_WTC,
                    "WTC-NWK" to Route.NWK_WTC,
                    "HOB-WTC" to Route.HOB_WTC,
                    "WTC-HOB" to Route.HOB_WTC,
                )

                fun String.toTitle(): Title =
                    extractRoutesTitle() ?: FreeformTitle(this)

                fun String.extractRoutesTitle(): RouteTitle? {
                    val routes = split(", ").mapNotNull { candidateStr ->
                        ROUTE_STRINGS.firstOrNull { candidateStr.trim().startsWith(it.first) }
                    }
                    return if (routes.isNotEmpty()) {
                        RouteTitle(
                            routes = routes
                                .sortedBy { it.first }
                                .map { it.second }
                                .toImmutableList(),
                            text = routes.fold(this) { str, route ->
                                str.removePrefix(route.first).removePrefix(", ").trim()
                            },
                        )
                    } else {
                        null
                    }
                }
            }
        }
    }

    @Immutable
    data class GroupedWithLlm(
        override val title: Title?,
        override val main: Single,
        override val history: ImmutableList<Single> = persistentListOf(),
        val modelName: String,
        val original: AlertData,
    ) : Grouped() {
        override val isElevator: Boolean = original.isElevator
    }

    @Immutable
    data class GroupedRaw(
        override val title: Title?,
        override val main: Single,
        override val history: ImmutableList<Single> = persistentListOf(),
        val originals: ImmutableList<Single> = persistentListOf(),
    ) : Grouped() {
        override val isElevator: Boolean = main.isElevator ||
            (title is Title.FreeformTitle && title.text?.isElevator() == true) ||
            (history.isNotEmpty() && history.all { it.isElevator })
    }
}

private fun String.dropBefore(delimiter: String): String =
    split(delimiter).drop(1).joinToString(delimiter).trim()

private fun String.getBefore(delimiter: String): String =
    split(delimiter).firstOrNull().orEmpty()

private fun String.capitalize(): String = replaceFirstChar {
    if (it.isLowerCase()) {
        it.titlecase(Locale.US)
    } else {
        it.toString()
    }
}

private fun String.addPeriod(): String = trim().let {
    if (it.endsWith(".") || it.isBlank()) it else "$it."
}
