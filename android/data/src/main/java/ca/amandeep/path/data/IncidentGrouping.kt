package ca.amandeep.path.data

import ca.amandeep.path.data.AlertData.Grouped.Title.Companion.extractRoutesTitle
import ca.amandeep.path.data.AlertData.Grouped.Title.RouteTitle
import ca.amandeep.path.data.AlertData.Single

private val causes = listOf(
    "network communication",
    "signal",
    "mechanical",
    "switch",
    "track",
    "sick passenger",
    "unattended package",
    "fire",
    "power",
    "flood",
    "disabled train",
    "police|papd",
).map { Regex("\\b($it)\\b", RegexOption.IGNORE_CASE) }
private val stations = Regex(
    """\b(NWK|HAR|JSQ|HOB|WTC|EXPL|NWPT|GRV|CHRS ST|(?:9|14|23|33) ST|NEWARK|HARRISON|JOURNAL SQUARE|HOBOKEN|NEWPORT|GROVE ST|EXCHANGE PLACE|WORLD TRADE CENTER)\b""",
)
private val followUp = Regex("continue|resuming|resolved|restored|still |remains? |earlier|back in service", RegexOption.IGNORE_CASE)
private val closed = Regex("resuming normal|normal service resumed|service restored|back in service", RegexOption.IGNORE_CASE)
private val prefix = Regex("""^(?:PATHAlert(?: Final)?(?: Update)?|Final Update|Update):\s*""", RegexOption.IGNORE_CASE)
private val travel = Regex("""NJT|cross.honor|alternate travel|https?://""", RegexOption.IGNORE_CASE)

private class Notice(val alert: Single) {
    private val text = alert.text.orEmpty().replaceFirst(prefix, "")
    private val title = text.substringBefore(".")
    private val route: RouteTitle? = title.extractRoutesTitle()

    // Don't mistake route endpoints or cross-honoring points for the incident location.
    private val detail = travel.split((route?.text ?: title) + ". " + text.substringAfter(".", ""), limit = 2).first()
    val cause = causes.firstOrNull { it.containsMatchIn(detail) }
    val locations = stations.findAll(detail.uppercase()).map { it.value }.toSet()
    val isClosed = closed.containsMatchIn(detail)
    val key = route?.routes ?: title
    val time = alert.date?.time

    fun follows(group: List<Notice>): Boolean {
        val last = group.last()
        if (key != last.key || last.isClosed || time == null || last.time == null) return false
        if (time - last.time !in 1L..90 * 60_000L || "Service Advisory" in text) return false
        val previousCause = group.asReversed().firstNotNullOfOrNull { it.cause }
        val previousLocation = group.lastOrNull { it.locations.isNotEmpty() }?.locations.orEmpty()
        if (cause != null && previousCause != null && cause != previousCause) return false
        if (locations.isNotEmpty() && previousLocation.isNotEmpty() && previousLocation != locations) return false
        if (route == null) return title.isNotBlank() && title != "PATH service changes:"
        if (cause != null && cause == previousCause) return true
        if (!followUp.containsMatchIn(detail) || time - last.time > 45 * 60_000L) return false
        return (locations.isNotEmpty() && locations == previousLocation) ||
            (cause == null && detail.substringAfter(".").isBlank())
    }
}

/** No incident IDs in RidePATH. Avoid attaching an ambiguous update to either incident. */
internal fun Iterable<Single>.incidentGroups(): List<List<Single>> {
    val groups = mutableListOf<MutableList<Notice>>()
    for (alert in sortedBy { it.date }) {
        val next = Notice(alert)
        val match = groups.singleOrNull { next.follows(it) }
        if (match == null) groups.add(mutableListOf(next)) else match.add(next)
    }
    return groups.sortedByDescending { it.last().time }.map { group -> group.asReversed().map { it.alert } }
}
