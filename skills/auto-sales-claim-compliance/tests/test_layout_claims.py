"""Grounded multi-panel range extraction without cross-model evidence leakage."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from layout_claims import spatial_range_candidates
from v03 import run_pipeline


def row(text, rect, start=0, page=1):
    return dict(text=text, rect=rect, start=start, end=start + len(text),
                page=page, source="real_ocr")


def sample():
    text = ["xiaomiYU7", "XlaomIYu7Pro", "XiaomIYu7Max",
            "835km", "770km", "760km", "96.3kWhCLTC续航",
            "96.3kWhCLTC续航", "101.7kWhCLTC续航"]
    rects = [[114,230,255,253], [426,228,609,253], [738,228,926,253],
             [114,261,339,345], [429,261,651,344], [742,258,966,346],
             [115,348,282,374], [429,348,595,374], [741,348,911,374]]
    rows, offset = [], 0
    for value, rect in zip(text, rects):
        rows.append(row(value, rect, offset))
        offset += len(value) + 1
    return "\n".join(text), rows


class LayoutClaimsTests(unittest.TestCase):
    def test_three_panels_have_independently_grounded_claims(self):
        text, rows = sample()
        candidates = spatial_range_candidates(rows)
        self.assertEqual(len(candidates), 3, candidates)
        self.assertEqual({c["quote"] for c in candidates}, {"835km", "770km", "760km"})
        for candidate in candidates:
            self.assertEqual(text[candidate["span"]["start"]:candidate["span"]["end"]], candidate["quote"])
            self.assertEqual(candidate["layout_context"]["standard"], "CLTC")
        results = run_pipeline({"text": text}, visual_candidates=candidates)
        ranges = [f for f in results["claims"] if f["category"] == "range_and_performance"]
        self.assertEqual(len(ranges), 3, ranges)
        self.assertEqual({f["metric"]["value"] for f in ranges}, {835, 770, 760})
        self.assertTrue(all(f["metric"]["standard"] == "CLTC" for f in ranges))
        self.assertTrue(all(f["outcome"] != "fact_conflict" for f in ranges))
        self.assertTrue(all(f["layout_context"]["caption_rect"] for f in ranges))
        self.assertEqual({f["scope"].get("document_trim") for f in ranges}, {None, "Pro", "Max"})

    def test_same_row_wrong_column_not_paired(self):
        text, rows = sample()
        rows[6]["rect"] = [900,348,1040,374]
        self.assertEqual({c["quote"] for c in spatial_range_candidates(rows)}, {"770km", "760km"})

    def test_caption_on_another_page_never_qualifies(self):
        _, rows = sample()
        rows[6]["page"] = 2
        self.assertEqual({c["quote"] for c in spatial_range_candidates(rows)}, {"770km", "760km"})

    def test_missing_standard_never_inferred(self):
        _, rows = sample()
        rows[6]["text"] = "96.3kWh满电续航"
        self.assertEqual({c["quote"] for c in spatial_range_candidates(rows)}, {"770km", "760km"})

    def test_unrelated_charging_gain_not_a_whole_vehicle_range(self):
        rows = [row("充电5分钟", [100,100,260,130]),
                row("200km", [100,148,270,210], 6),
                row("增加续航", [100,215,260,235], 12)]
        self.assertEqual(spatial_range_candidates(rows), [])


if __name__ == "__main__":
    unittest.main()
