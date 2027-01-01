package ca.amandeep.path.data.model

import ca.amandeep.path.data.AlertData
import ca.amandeep.path.data.AlertDatas.Companion.getGroupedAlerts
import ca.amandeep.path.data.AlertDatas.Companion.toAlertDatas
import ca.amandeep.path.data.summaryRequest
import ca.amandeep.path.data.withSummary
import com.google.common.truth.Truth.assertThat
import com.squareup.moshi.Moshi
import org.junit.Test
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

class IncidentGroupingTest {
    private val eastern = DateTimeFormatter
        .ofPattern("MM/dd/yyyy hh:mm a", Locale.US)
        .withZone(ZoneId.of("America/New_York"))

    @Test
    fun realSequencesPreserveOriginalsAndBoundContext() {
        val json = requireNotNull(javaClass.getResource("/grouped.json")).readText()
        val cases = Moshi
            .Builder()
            .build()
            .adapter(List::class.java)
            .fromJson(json)!!
        val incidents = cases.associate { row ->
            row as Map<*, *>
            val updates = (row["updates"] as List<*>).map {
                it as Map<*, *>
                eastern.format(OffsetDateTime.parse(it["time"] as String)) to it["text"] as String
            }
            row["case"] to updates
        }
        val failures = incidents.filterValues { updates ->
            val result = updates.toAlertDatas().getGroupedAlerts()
            result.size != 1 || (result.first() as? AlertData.GroupedRaw)?.originals?.size != updates.size
        }
        assertThat(failures.keys).isEmpty()
        incidents.forEach { (_, updates) ->
            val groups = updates.toAlertDatas().getGroupedAlerts()
            assertThat(groups.size).isEqualTo(1)
            val group = groups.single() as AlertData.GroupedRaw
            val request = requireNotNull(group.summaryRequest())
            assertThat(request.latest.text).isEqualTo(updates.first().second.trim())
            assertThat(request.history.map { it.text })
                .containsExactlyElementsIn(
                    updates.drop(1).map { it.second.trim() },
                ).inOrder()
            assertThat(request.cacheKey()).isNotEqualTo(request.copy(history = emptyList()).cacheKey())
            val result = group.withSummary(SummarizeApiResponse("", "", LlmResult("Resuming."), llmType = "slow"))
            assertThat((result as AlertData.GroupedWithLlm).history).isEqualTo(group.originals)
            assertThat(result.original).isEqualTo(group)
            assertThat(group.withSummary(SummarizeApiResponse("", "", LlmResult("")))).isSameInstanceAs(group)
        }
        val nearby = incidents.getValue("newark-police") + incidents.getValue("harrison-police")
        assertThat(nearby.toAlertDatas().getGroupedAlerts()).hasSize(2)
    }

    @Test
    fun separateUnrelatedIncidentsAndDoNotAbsorbSubsetRoutes() {
        val groups = listOf(
            "6/5/2023 01:01 PM" to "NWK-WTC delayed. Signal problem at JSQ.",
            "6/5/2023 01:02 PM" to "NWK-WTC delayed. Signal problem at NWK.",
            "6/5/2023 01:03 PM" to "NWK-WTC delayed. Mechanical problem at NWK.",
            "6/5/2023 01:04 PM" to "NWK-WTC, HOB-33 delayed. Signal problem at JSQ.",
            "6/5/2023 01:05 PM" to "NWK-WTC delays continue.",
            "6/5/2023 04:05 PM" to "NWK-WTC delayed. Another signal issue at JSQ.",
        ).toAlertDatas().getGroupedAlerts()
        assertThat(groups).hasSize(6)
    }

    @Test
    fun onlyThreePriorMessagesGoToModel() {
        val raw = (1..6)
            .map {
                "6/5/2023 01:0$it PM" to "NWK-WTC delays continue. Signal problem at JSQ. Report $it."
            }.toAlertDatas()
            .getGroupedAlerts()
            .single() as AlertData.GroupedRaw
        assertThat(raw.originals).hasSize(6)
        assertThat(raw.summaryRequest()!!.history).hasSize(3)
    }
}
