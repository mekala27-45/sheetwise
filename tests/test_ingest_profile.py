import unittest
from datetime import date

from sheetwise.ingest import IngestError, parse_table
from sheetwise.profile import profile_table, render_profile


class IngestTest(unittest.TestCase):
    def test_csv_types_and_row_ids(self):
        table = parse_table(
            "id,region,units,revenue,active,order_date\n"
            "1,West,10,100.5,true,2026-01-05\n"
            "2,East,4,80,false,2026-01-06\n"
        )
        types = {c.name: c.type for c in table.columns}
        self.assertEqual(
            types,
            {
                "id": "integer",
                "region": "text",
                "units": "integer",
                "revenue": "float",
                "active": "boolean",
                "order_date": "date",
            },
        )
        self.assertEqual(table.row_ids, [2, 3])
        self.assertEqual(table.rows[0][5], date(2026, 1, 5))
        self.assertEqual(table.rows[1][3], 80.0)

    def test_tsv_and_null_tokens(self):
        table = parse_table(
            "region\tunits\nWest\t10\nEast\tNA\nNorth\t\n", delimiter="\t"
        )
        self.assertEqual(table.values("units"), [10, None, None])
        self.assertEqual(table.column("units").type, "integer")

    def test_ragged_rows_skipped_and_reported(self):
        table = parse_table("a,b\n1,2\n3\n4,5\n")
        self.assertEqual(table.row_count, 2)
        self.assertEqual(table.skipped_lines, [3])
        self.assertEqual(table.row_ids, [2, 4])

    def test_duplicate_and_blank_headers_made_unique(self):
        table = parse_table("value,value,\n1,2,3\n")
        self.assertEqual(
            [c.name for c in table.columns], ["value", "value_2", "column_3"]
        )

    def test_quoted_commas_and_mixed_types_become_text(self):
        table = parse_table('name,code\n"Acme, Inc",123\nBeta,abc\n')
        self.assertEqual(table.rows[0][0], "Acme, Inc")
        self.assertEqual(table.column("code").type, "text")

    def test_empty_input_raises(self):
        with self.assertRaises(IngestError):
            parse_table("")

    def test_header_only_table(self):
        table = parse_table("a,b\n")
        self.assertEqual(table.row_count, 0)


class ProfileTest(unittest.TestCase):
    def test_profile_statistics(self):
        table = parse_table(
            "region,units\nWest,10\nWest,20\nEast,\nEast,30\n"
        )
        profile = profile_table(table)
        self.assertEqual(profile.row_count, 4)
        region, units = profile.columns
        self.assertEqual(region.distinct_count, 2)
        self.assertEqual(region.top_values[0], ("East", 2))
        self.assertEqual(units.null_count, 1)
        self.assertEqual(units.minimum, 10)
        self.assertEqual(units.maximum, 30)
        self.assertAlmostEqual(units.mean, 20.0)
        rendered = render_profile(profile)
        self.assertIn("region (text)", rendered)
        self.assertIn("nulls 1", rendered)


if __name__ == "__main__":
    unittest.main()
