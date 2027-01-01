from unittest import TestCase
from evaluation.run import dataset
from src.llm.areas import grounded_areas
from src.models import PathLine, PathStation


class ReplacementTests(TestCase):
    def test_original_shuttle_failure(self):
        row = next(r for r in dataset() if r["case"] == "replacement-trains-and-buses")
        for lines, stations in [
            ([], []),
            ([PathLine.NWK_WTC], [PathStation.HAR, PathStation.JSQ]),
        ]:
            with self.subTest(lines=lines):
                actual, stops = grounded_areas(row["alert"], lines, stations)
                self.assertEqual(actual, [])
                self.assertCountEqual(stops, row["affected_stations"])

    def test_route_and_alternative(self):
        lines = [PathLine.HOB_33]
        text = "HOB-33 suspended. Shuttle buses between HOB and Newport instead of Exchange Place."
        self.assertEqual(
            grounded_areas(text, lines, []), (lines, [PathStation.HOB, PathStation.NEW])
        )

    def test_other_station_change_is_preserved(self):
        text = "Hoboken closed. Replacement buses serving Newark, Harrison and JSQ."
        self.assertEqual(
            grounded_areas(text, [], [PathStation.HOB]),
            ([], [PathStation.HOB, PathStation.NWK, PathStation.HAR, PathStation.JSQ]),
        )

    def test_unrelated_shuttle(self):
        text = "NWK-WTC delayed. Airport shuttle buses between Newark and Harrison."
        lines = [PathLine.NWK_WTC]
        self.assertEqual(grounded_areas(text, lines, []), (lines, []))
