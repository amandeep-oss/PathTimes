package ca.amandeep.path.data

import com.squareup.moshi.JsonClass
import com.squareup.moshi.Moshi

@JsonClass(generateAdapter = true)
data class IncidentUpdate(val time: Long, val text: String)

@JsonClass(generateAdapter = true)
data class GroupSummaryRequest(val latest: IncidentUpdate, val history: List<IncidentUpdate>) {
    fun cacheKey(): String = "group-v1:" + adapter.toJson(this)

    companion object {
        private val adapter by lazy { Moshi.Builder().build().adapter(GroupSummaryRequest::class.java) }
    }
}

fun AlertData.GroupedRaw.summaryRequest(): GroupSummaryRequest? {
    val messages = originals.take(4).map {
        IncidentUpdate(it.date?.time ?: return null, it.text?.takeIf { text -> text.isNotBlank() } ?: return null)
    }
    return GroupSummaryRequest(messages.firstOrNull() ?: return null, messages.drop(1))
}
