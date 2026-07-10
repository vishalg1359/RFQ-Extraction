from pydantic import TypeAdapter

from app.schemas import IngestResult


def test_rfq_result_schema_accepts_required_shape():
    adapter = TypeAdapter(IngestResult)
    result = adapter.validate_python(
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
    assert result.isRfq is True


def test_non_rfq_result_schema_accepts_required_shape():
    adapter = TypeAdapter(IngestResult)
    result = adapter.validate_python(
        {"isRfq": False, "confidence": 0.95, "reason": "Order confirmation, not an RFQ"}
    )
    assert result.isRfq is False
