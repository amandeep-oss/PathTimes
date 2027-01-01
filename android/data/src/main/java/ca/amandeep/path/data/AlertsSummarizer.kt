package ca.amandeep.path.data

import android.content.Context
import ca.amandeep.path.data.model.SummarizeApiResponse
import com.github.ajalt.timberkt.d
import com.squareup.moshi.JsonDataException
import kotlinx.collections.immutable.toImmutableList
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import retrofit2.HttpException
import java.io.IOException

class AlertsSummarizer(private val summarizerApi: PathAlertsSummarizerApiService, context: Context) {
    private val alertCache = AlertCache(context)

    fun Iterable<AlertData>.maybeSummarizeAlertDatas(): Flow<List<AlertData>> {
        val alertFlows = map { alertData ->
            alertData
                .maybeSummarizeAlertData()
                .onStart { emit(alertData) }
                .catch { error ->
                    // Preserve the most recent original or cached alert on a failed refresh.
                    if (error !is IOException && error !is HttpException && error !is JsonDataException) throw error
                    d { "Alert summary unavailable: ${error.javaClass.simpleName}" }
                }
        }
        return if (alertFlows.isEmpty()) {
            flowOf(emptyList())
        } else {
            combine(alertFlows) { it.toList() }
        }
    }

    private fun AlertData.maybeSummarizeAlertData(): Flow<AlertData> =
        if (this is AlertData.GroupedRaw) {
            val group = summaryRequest()
            if (group == null) {
                flowOf(this)
            } else {
                summarizeAlertText(group.cacheKey(), group).map { response ->
                    withSummary(response)
                }
            }
        } else if (this is AlertData.Single && !text.isNullOrBlank()) {
            summarizeAlertText(text).map { summarizeApiResponse ->
                val summarizedText = summarizeApiResponse.result.text.ifBlank { summarizeApiResponse.summary }
                d { "summarized alert: $summarizedText" }
                if (summarizedText.isNotBlank()) {
                    createSummarizedAlertData(summarizedText, summarizeApiResponse)
                } else {
                    this
                }
            }
        } else {
            flowOf(this)
        }

    private fun summarizeAlertText(text: String, group: GroupSummaryRequest? = null): Flow<SummarizeApiResponse> = flow {
        d { "starting summary... of $text" }

        // Check cache first
        val cachedResult = alertCache.get(text)
        if (cachedResult != null) {
            d { "returning cached summary for: $text (cache hit, will refresh)" }
            emit(cachedResult)
        }

        // Refresh even after a cache hit to pick up background upgrades.
        val result = if (group == null) summarizerApi.summarize(text, "b") else summarizerApi.summarizeGroup(group)
        alertCache.put(text, result)
        emit(result)
    }

    private fun AlertData.Single.createSummarizedAlertData(
        summarizedText: String,
        summarizeApiResponse: SummarizeApiResponse,
    ): AlertData {
        val newAlert = copy(text = summarizedText)
        val response = summarizeApiResponse.result
        val affectedArea = response.affectedArea
        val routes = affectedArea?.affectedRoutes
        val stations = affectedArea?.affectedStations

        val title = when {
            !routes.isNullOrEmpty() -> {
                AlertData.Grouped.Title.RouteTitle(
                    routes = routes.toImmutableList(),
                    text = "",
                )
            }

            !stations.isNullOrEmpty() -> {
                AlertData.Grouped.Title.StationTitle(
                    stations = stations.toImmutableList(),
                    text = "",
                )
            }

            else -> {
                null
            }
        }

        return if (title != null) {
            AlertData.GroupedWithLlm(
                title = title,
                main = newAlert,
                modelName = summarizeApiResponse.llmType.orEmpty(),
                original = this,
            )
        } else {
            newAlert
        }
    }
}

fun AlertData.GroupedRaw.withSummary(response: SummarizeApiResponse): AlertData {
    val summary = response.result.text.ifBlank { response.summary }
    if (summary.isBlank()) return this
    val routeTitle = title as? AlertData.Grouped.Title.RouteTitle
    val routes = response.result.affectedArea?.affectedRoutes
    val stations = response.result.affectedArea?.affectedStations
    // The current PATH header outranks any inferred or historical route.
    val heading = when {
        routeTitle != null -> {
            routeTitle.copy(text = "")
        }

        !routes.isNullOrEmpty() -> {
            AlertData.Grouped.Title.RouteTitle(
                routes.toImmutableList(),
                "",
            )
        }

        !stations.isNullOrEmpty() -> {
            AlertData.Grouped.Title.StationTitle(
                stations.toImmutableList(),
                "",
            )
        }

        else -> {
            null
        }
    }
    return AlertData.GroupedWithLlm(
        title = heading,
        main = main.copy(text = summary),
        history = originals,
        modelName = response.llmType.orEmpty(),
        original = this,
    )
}
