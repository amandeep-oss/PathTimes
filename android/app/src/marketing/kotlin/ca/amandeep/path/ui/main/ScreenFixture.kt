package ca.amandeep.path.ui.main

import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.windowsizeclass.ExperimentalMaterial3WindowSizeClassApi
import androidx.compose.material3.windowsizeclass.WindowSizeClass
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import ca.amandeep.path.data.AlertData
import ca.amandeep.path.data.AlertDatas
import ca.amandeep.path.data.model.Direction
import ca.amandeep.path.data.model.Route
import ca.amandeep.path.data.model.StationName
import ca.amandeep.path.data.model.UpcomingTrain
import ca.amandeep.path.main.core.AlertsUiModel
import ca.amandeep.path.main.core.MainUiModel
import ca.amandeep.path.main.core.Result
import ca.amandeep.path.main.core.UiUpcomingTrain
import ca.amandeep.path.main.core.UserState
import ca.amandeep.path.main.core.toUiStation
import ca.amandeep.path.strings.R
import ca.amandeep.path.util.ConnectionState
import ca.amandeep.ui.core.LastUpdatedUiModel
import ca.amandeep.ui.core.theme.PATHTheme
import kotlinx.collections.immutable.ImmutableList
import kotlinx.collections.immutable.persistentListOf
import kotlinx.collections.immutable.toImmutableList
import ui.main.OverflowItems
import java.util.Date
import kotlin.time.Duration.Companion.minutes

internal class ScreenFixture(
    private val alertsExpanded: Boolean?,
    private val showHelpGuide: Boolean = false,
    private val shortenNames: Boolean = false,
    private val showOppositeDirection: Boolean = true,
) {
    @OptIn(ExperimentalMaterial3WindowSizeClassApi::class)
    @Composable
    fun Render() {
        val configuration = LocalConfiguration.current
        val lastUpdated = remember { mutableStateOf(LastUpdatedUiModel(R.string.seconds, 0, true, 0)) }
        PATHTheme(
            darkTheme = isSystemInDarkTheme(),
            dynamicColor = false,
        ) {
            Box(
                Modifier
                    .background(MaterialTheme.colorScheme.background),
            ) {
                Column {
                    StatusBar()
                    Scaffold(
                        topBar = {
                            // Pixel 9 includes a cutout inset. The synthetic status bar already reserves that space.
                            TopBar(
                                modifier = Modifier.consumeWindowInsets(WindowInsets.safeDrawing),
                            ) {
                                OverflowItems(
                                    forceRefresh = {},
                                    shortenNamesPref = false,
                                    setShortenNamesPref = {},
                                    showOppositeDirectionPref = false,
                                    setShowOppositeDirectionPref = {},
                                    showElevatorAlertsPref = false,
                                    showHelpGuidePref = false,
                                    setShowElevatorAlertsPref = {},
                                    setShowHelpGuidePref = {},
                                    showModelNamePref = false,
                                    setShowModelNamePref = {},
                                    aiSummarizeAlertsPref = false,
                                    setAiSummarizeAlertsPref = {},
                                    showDebugOptions = false,
                                    anyLocationPermissionsGranted = false,
                                )
                            }
                        },
                    ) {
                        LoadedScreen(
                            modifier = Modifier.padding(it),
                            requireOptionalLocationItem = {},
                            uiModel = MainUiModel(
                                arrivals = Result.Valid(
                                    lastUpdated = System.currentTimeMillis(),
                                    data = arrivalsData(),
                                ),
                                alerts = Result.Valid(
                                    lastUpdated = System.currentTimeMillis(),
                                    data = alertsData(),
                                ),
                            ),
                            connectivityState = ConnectionState.Available,
                            anyLocationPermissionsGranted = true,
                            userState = UserState(
                                shortenNames = shortenNames,
                                showOppositeDirection = showOppositeDirection,
                                showElevatorAlerts = false,
                                showHelpGuide = showHelpGuide,
                                isInNJ = false,
                            ),
                            setShowingOppositeDirection = {},
                            setShowElevatorAlerts = {},
                            snackbarState = remember { SnackbarHostState() },
                            lastUpdatedState = lastUpdated,
                            now = System.currentTimeMillis(),
                            setShowHelpGuide = {},
                            alertsExpanded = alertsExpanded == true,
                            showDirectionWarning = false,
                            setAlertsExpanded = {},
                            setShowDirectionWarning = {},
                            windowSizeClass = WindowSizeClass.calculateFromSize(
                                DpSize(
                                    width = configuration.screenWidthDp.dp,
                                    height = configuration.screenHeightDp.dp,
                                ),
                            ),
                        )
                    }
                }
            }
        }
    }

    private fun alertsData(): AlertsUiModel = AlertDatas(
        persistentListOf(
            AlertData.GroupedRaw(
                title = AlertData.Grouped.Title.RouteTitle(
                    routes = persistentListOf(Route.NWK_WTC),
                    text = "delayed",
                ),
                main = AlertData.Single(
                    text = "Work is ongoing to correct a signal problem at Exchange Place",
                    date = Date(System.currentTimeMillis() - 14.minutes.inWholeMilliseconds),
                ),
                history = persistentListOf(
                    AlertData.Single(
                        "Something",
                        date = Date(),
                    ),
                ),
            ),
            AlertData.GroupedRaw(
                title = AlertData.Grouped.Title.RouteTitle(
                    routes = persistentListOf(Route.HOB_33, Route.JSQ_33),
                    text = "resuming normal service",
                ),
                main = AlertData.Single(
                    text = "Crew resolved the earlier mechanical problem at JSQ",
                    date = Date(System.currentTimeMillis() - 124.minutes.inWholeMilliseconds),
                ),
                history = persistentListOf(
                    AlertData.Single(
                        "Something",
                        date = Date(),
                    ),
                ),
            ),
        ).takeUnless { alertsExpanded == null }.orEmpty().toImmutableList(),
    )

    private fun arrivalsData() = persistentListOf(
        StationName.WTC.toUiStation() to listOf(
            mockTrain(
                route = Route.HOB_WTC,
                direction = Direction.ToNJ,
                minsToArrival = 0,
                showDirectionHelpText = true,
            ),
            mockTrain(
                route = Route.NWK_WTC,
                direction = Direction.ToNJ,
                minsToArrival = 4,
                alerts = (alertsData().alerts.getOrNull(0) as? AlertData.Grouped)?.let { persistentListOf(it) } ?: persistentListOf(),
                forceAlertsOpen = alertsExpanded == true,
            ),
            mockTrain(
                route = Route.HOB_WTC,
                direction = Direction.ToNJ,
                minsToArrival = 12,
            ),
        ).toTrainList(),
        StationName.CHR.toUiStation() to listOf(
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNJ,
                minsToArrival = 2,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNJ,
                minsToArrival = 14,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 5,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 18,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 1,
                isInOppositeDirection = false,
                showDirectionHelpText = true,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 12,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 3,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 14,
                isInOppositeDirection = false,
            ),
        ).toTrainList(),
        StationName.S9.toUiStation() to listOf(
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNJ,
                minsToArrival = 0,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNJ,
                minsToArrival = 12,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 3,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 14,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 4,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 15,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 7,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 19,
                isInOppositeDirection = false,
            ),
        ).toTrainList(),
        StationName.S14.toUiStation() to listOf(
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNJ,
                minsToArrival = 9,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 0,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNJ,
                minsToArrival = 10,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 1,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.JSQ_33,
                direction = Direction.ToNY,
                minsToArrival = 19,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 10,
                isInOppositeDirection = false,
            ),
            mockTrain(
                route = Route.HOB_33,
                direction = Direction.ToNY,
                minsToArrival = 22,
                isInOppositeDirection = false,
            ),
        ).toTrainList(),
    )

    private fun mockTrain(
        route: Route,
        direction: Direction,
        minsToArrival: Int,
        isInOppositeDirection: Boolean = true,
        showDirectionHelpText: Boolean = false,
        alerts: ImmutableList<AlertData.Grouped> = persistentListOf(),
        forceAlertsOpen: Boolean = false,
    ): UiUpcomingTrain? = UiUpcomingTrain(
        UpcomingTrain(
            route = route,
            direction = direction,
            minsToArrival = minsToArrival,
        ),
        arrivalInMinutesFromNow = minsToArrival,
        isInOppositeDirection = isInOppositeDirection,
        showDirectionHelpText = showDirectionHelpText,
        alerts = alerts,
        forceAlertsOpen = forceAlertsOpen,
        direction = direction,
    ).takeUnless { !showOppositeDirection && !isInOppositeDirection }

    private fun List<UiUpcomingTrain?>.toTrainList() = filterNotNull()
        .sortedWith(compareBy({ it.direction }, { it.arrivalInMinutesFromNow }))
        .toImmutableList()
}
