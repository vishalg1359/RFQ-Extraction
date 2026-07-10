import unittest

from app.catalog import canonical_manufacturer, lookup_part, manufacturer_matches
from app.schemas import NonRfqResult, RfqResult
from app.verifier import add_grounding_warnings


def _rfq(line_items, warnings=None):
    return RfqResult(
        isRfq=True,
        confidence=0.9,
        customer={"name": None, "email": None, "phone": None, "company": None},
        request={"dueDate": None, "priority": "medium", "specialInstructions": None},
        lineItems=line_items,
        warnings=warnings or [],
    )


class CatalogTests(unittest.TestCase):
    def test_lookup_is_format_insensitive(self):
        self.assertIsNotNone(lookup_part("lm358n"))
        self.assertIsNotNone(lookup_part("AMS1117-3.3"))
        self.assertIsNotNone(lookup_part("ams1117 3.3"))
        self.assertIsNone(lookup_part("NOT-A-REAL-PART"))

    def test_manufacturer_alias_resolution(self):
        self.assertEqual(canonical_manufacturer("TI"), "Texas Instruments")
        self.assertEqual(canonical_manufacturer("ON Semi"), "ON Semiconductor")
        self.assertTrue(manufacturer_matches("TI", "Texas Instruments"))
        self.assertFalse(manufacturer_matches("International Rectifier", "Infineon Technologies"))

    def test_manufacturer_short_and_full_spelling_match(self):
        # Robust to the catalog using a shorter or longer canonical spelling,
        # even for makers with no alias-table entry (exercises the prefix path).
        self.assertTrue(manufacturer_matches("Diodes", "Diodes Incorporated"))
        self.assertTrue(manufacturer_matches("Diodes Incorporated", "Diodes"))
        self.assertFalse(manufacturer_matches("Diodes", "Diotec"))


class VerifierTests(unittest.TestCase):
    def test_non_rfq_passes_through(self):
        result = NonRfqResult(isRfq=False, confidence=0.9, reason="newsletter")
        self.assertIs(add_grounding_warnings(result, "anything"), result)

    def test_grounded_catalog_part_produces_no_warning(self):
        result = _rfq([{"partNumber": "LM358N", "quantity": 500}])
        out = add_grounding_warnings(result, "Please quote LM358N, qty 500")
        self.assertEqual(out.warnings, [])

    def test_invented_part_is_flagged(self):
        result = _rfq([{"partNumber": "ZZ9999-FAKE", "quantity": 10}])
        out = add_grounding_warnings(result, "Please quote something, qty 10")
        self.assertTrue(any("was not found" in w and "catalog" in w for w in out.warnings))

    def test_catalog_part_missing_from_source_is_flagged_softly(self):
        result = _rfq([{"partNumber": "LM358N", "quantity": 500}])
        out = add_grounding_warnings(result, "qty 500 of the usual op-amp")
        self.assertTrue(any("known catalog part" in w for w in out.warnings))

    def test_grounding_is_punctuation_insensitive(self):
        # 'AMS1117-3.3' should ground against 'AMS1117 3.3' in the source,
        # not produce a spurious "not found" warning.
        result = _rfq([{"partNumber": "AMS1117-3.3", "quantity": 200}])
        out = add_grounding_warnings(result, "Need AMS1117 3.3 regulator, qty 200")
        self.assertFalse(any("was not found" in w for w in out.warnings))
        self.assertFalse(any("did not appear verbatim" in w for w in out.warnings))

    def test_manufacturer_mismatch_is_flagged(self):
        result = _rfq([{"partNumber": "IRFZ44N", "manufacturer": "International Rectifier", "quantity": 100}])
        out = add_grounding_warnings(result, "IRFZ44N qty 100")
        self.assertTrue(any("does not match the catalog" in w for w in out.warnings))

    def test_alias_manufacturer_is_not_flagged(self):
        result = _rfq([{"partNumber": "NE555P", "manufacturer": "TI", "quantity": 150}])
        out = add_grounding_warnings(result, "NE555P qty 150")
        self.assertFalse(any("does not match the catalog" in w for w in out.warnings))


if __name__ == "__main__":
    unittest.main()
