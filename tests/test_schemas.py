import unittest

from pydantic import TypeAdapter

from app.schemas import STUB_CONFIDENCE, IngestResult

_ADAPTER = TypeAdapter(IngestResult)


class SchemaContractTests(unittest.TestCase):
    def test_rfq_result_schema_accepts_required_shape(self):
        result = _ADAPTER.validate_python(
            {
                "isRfq": True,
                "confidence": 0.9,
                "customer": {"name": "John", "email": None, "phone": None, "company": "Acme"},
                "request": {"dueDate": None, "priority": "medium", "specialInstructions": None},
                "lineItems": [
                    {
                        "partNumber": "LM358N",
                        "manufacturer": "TI",
                        "description": None,
                        "quantity": 500,
                        "targetPrice": None,
                        "notes": None,
                    }
                ],
                "warnings": [],
            }
        )
        self.assertIs(result.isRfq, True)

    def test_non_rfq_result_schema_accepts_required_shape(self):
        result = _ADAPTER.validate_python(
            {"isRfq": False, "confidence": 0.95, "reason": "Order confirmation, not an RFQ"}
        )
        self.assertIs(result.isRfq, False)

    def test_stub_confidence_sentinel_is_accepted(self):
        rfq = _ADAPTER.validate_python(
            {
                "isRfq": True,
                "confidence": STUB_CONFIDENCE,
                "customer": {"name": None, "email": None, "phone": None, "company": None},
                "request": {"dueDate": None, "priority": "medium", "specialInstructions": None},
                "lineItems": [],
                "warnings": ["stub"],
            }
        )
        self.assertEqual(rfq.confidence, STUB_CONFIDENCE)

        non_rfq = _ADAPTER.validate_python(
            {"isRfq": False, "confidence": STUB_CONFIDENCE, "reason": "stub"}
        )
        self.assertEqual(non_rfq.confidence, STUB_CONFIDENCE)


if __name__ == "__main__":
    unittest.main()
