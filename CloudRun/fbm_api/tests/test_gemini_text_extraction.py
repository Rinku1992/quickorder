import os
import sys
import json

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from models import (
    GeminiTextExtractionRequest,
    StructuredOutputDict,
    Example,
    DocAITextExtractionRequest,
)
from routes.gemini_text_extraction import (
    _gemini_text_extraction,
)

from routes.docai_text_extraction import (
    _perform_text_extraction,
)

from services import GCSFileManager

from config import get_settings

settings = get_settings()


DELIVERY_INSTRUCTIONS_EXTRACTION = {
    # "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', 'Job', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata.",
    # "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata. (8) If no valid delivery notes are found, return an empty list instead of extracting incorrect or irrelevant information.",
    "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', 'Job Name', 'Delivery Location', 'Stocking Method', 'Urgency', 'Onsite Contact', 'Requested By', 'Subtotal', 'Tax', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata. (8) If no valid delivery notes are found, return an empty list instead of extracting incorrect or irrelevant information.",
    "examples": [
        {
            "input": "PURCHASE ORDER\nVendor: FBM\nJob Name: SGHNC\nSHIP TO: 5555 Grossmont Center Dr. La Mesa, 91942\nDate Ordered: 6/25/24\nTable:\nITEM # | QTY. / UNIT | TRADE / PHASE | DESCRIPTION | UNIT PRICE | AREA / LABEL | RECVD\n1 | 8 | 1201 | Single Story 111B walls | - | - | -\nDelivery Instructions / Comments:\nLayton Construction Site – Call Manny Valdivia Before Arrival to Coordinate Delivery Area.\nEnter off Center Dr. – DO NOT ENTER HOSPITAL DRIVEWAY AREAS",
            "output": {
                "delivery_notes": [
                    "Single Story 111B walls",
                    "Layton Construction Site - Call Manny Valdivia Before Arrival to Coordinate Delivery Area.",
                    "Enter off Center Dr. - DO NOT ENTER HOSPITAL DRIVEWAY AREAS",
                ]
            },
        },
        {
            "input": "PURCHASE ORDER\nVendor: Raymond-San Diego Inc.\nSHIP TO: FOOD HALL\nDate Ordered: 4/20/2022\nNotes: TRAILER 'C', TEMP DOOR\nTable:\nItem Code | Cost Code | Description | Unit Size | Order Qty | Unit Price | Extended\n1 | DOORFRAMEACC | 000931 | DOOR AND FRAME ACCESSORIES | 1.00 EA | 1.00 EA | 60.0000 | 60.00\nDelivery Location: 54A 30 BRN HEADER\n2 | DOORFRAMEACC | 000931 | DOOR AND FRAME ACCESSORIES | 1.00 EA | 1.00 EA | 180.0000 | 180.00\nDelivery Location: 54A 70 BRN 340 RV TS",
            "output": {
                "delivery_notes": [
                    "TRAILER 'C'",
                    "TEMP DOOR",
                    "54A 30 BRN HEADER",
                    "54A 70 BRN 340 RV TS",
                ]
            },
        },
        {
            "input": "PURCHASE ORDER\nVendor: ABC Supplies\nPurchase Order No.: 567890\nDate Ordered: 6/10/2024\nShip To: 789 Industrial Rd, Houston, TX\nDelivery Date: 6/15/2024\nTable:\nITEM # | DESCRIPTION | UNIT PRICE | QTY\n1 | Steel Beams | $100.00 | 50",
            "output": {"delivery_notes": []},
        },
        {
            "input": 'PURCHASE ORDER\nVendor: GEORGE M. RAYMOND CO.-NEVADA\nShip To: GMR LAS VEGAS WAREHOUSE, 6435 S VALLEY VIEW BLVD, LAS VEGAS, NV 89118\nDate Ordered: 8/22/2024\nDelivery Date: 8/23/2024\nDelivery Location: Warehouse\nNotes:\n\nTable:\nItem Code | Cost Code | Description | Unit Size | Order Qty | Unit Price | Extended\n1 | DUR053 | 000902 | 5/8" CEMENT BOARD DUROCK USG | 1.0490 MSF | 160.00 EA | 33.5680 | 5,370.88\n2 | XSM168P | 000902 | 5/8" MOLD GUARD FIREGUARD | 0.3690 MSF | 160.00 EA | 11.8080 | 1,889.28\n\nIMPORTANT!\nOur Order Number MUST appear on all invoices, packages, etc. No invoice will be paid without a receiver.',
            "output": {"delivery_notes": []},
        },
    ],
    "response_schema": {
        "type": "OBJECT",
        "properties": {
            "delivery_notes": {
                "type": "ARRAY",
                "items": {"type": "STRING"},
                "description": "An array of extracted delivery instructions from the document text.",
            }
        },
        "required": ["delivery_notes"],
    },
    "response_mime_type": "application/json",
    "input_prefix": "Document Data: ",
}


from typing import List, Dict, Any
import time


def create_gemini_text_extraction_request(
    gcs_uri: str,
    ocr_text: str,
    entities: List[Dict[str, Any]],
    generation_config: StructuredOutputDict,
) -> GeminiTextExtractionRequest:
    """
    Helper function to create a GeminiTextExtractionRequest object.

    Args:
        gcs_uri (str): The GCS URI of the document.
        project_id (str): The GCP project ID.


    Returns:
        GeminiTextExtractionRequest: The request object.
    """

    return GeminiTextExtractionRequest(
        gcs_uri=gcs_uri,
        doc_ai_ocr_text=ocr_text,
        doc_ai_entities=entities,
        multimodal=True,
        structured_output_dict=generation_config,
    )


def test_perform_gemini_extraction_success():

    test_documents = [
        {
            "gs://st-fbm-us-ap-po-client-training-dev/Brady/310010292.pdf": True
        },  # Identify Single Story 11b Walls
        {
            "gs://st-fbm-us-ap-po-client-intake-dev/Standara-901/BS00955.pdf": True
        },  # Identify level 11, level 12 text (customer_item_notes) and Layton Construction Site ... (customer_header_notes)
        {
            "gs://st-fbm-us-ap-po-client-intake-dev/Raymond So Cal/PO615575 - NB Lvl 1 Condenser Room.pdf": True
        },  # Identify South Building / North Building (customer_item_notes)
        {
            "gs://st-fbm-us-ap-po-client-intake-dev/Raymond Vegas/PO #232881 Warehouse Board.pdf": False
        },  # Should return empty list
    ]

    document_outputs = {}

    for test_case in test_documents:
        doc_uri = list(test_case.keys())[0]
        notes_found = test_case[doc_uri]
        print("\n\n")
        print("Processing document:", doc_uri)
        print("\n\n")

        # Creat docai_text_extraction request
        text_extraction_request = DocAITextExtractionRequest(
            gcs_uri=doc_uri,
            project_id=settings.PROJECT_ID,
            processor_model_id=settings.EXTRACTOR_PROCESSOR_ID,
            processor_model_version_id=settings.EXTRACTOR_PROCESSOR_VERSION_ID,
            batch=False,
        )
        # Perform text extraction
        response = _perform_text_extraction(text_extraction_request)

        # response_dict = response.model_dump()
        # Extract the OCR text

        try:
            ocr_text = response.documents[0].model_dump()["docai"]["text"]
            entities = response.documents[0].model_dump()["docai"]["entities"]

            request_object = create_gemini_text_extraction_request(
                gcs_uri=doc_uri,
                ocr_text=ocr_text,
                entities=entities,
                generation_config=DELIVERY_INSTRUCTIONS_EXTRACTION,
            )

            response = _gemini_text_extraction(request_object)

            resp_dict = response.model_dump()

            # Check if the delivery notes were found matches our expected amount (notes_found variable above)
            assert (
                len(resp_dict["gemini_output"]["output"]["delivery_notes"]) > 0
            ) == notes_found, f"{doc_uri} identified {len(response['gemini_output']['output']['delivery_notes'])} delivery notes where we expected {'>1' if notes_found else '0'}"
            # Check the response
            assert response.status == "success"
            assert (
                response.gemini_output is not None
            ), "Documents field should not be None"
            assert (
                len(resp_dict["gemini_output"]) > 0
            ), "Documents list should not be empty"

            document_outputs[doc_uri] = resp_dict
        except Exception as e:
            print(f"Error processing document {doc_uri}: {e}")

    print(json.dumps(document_outputs, indent=4))


if __name__ == "__main__":
    test_perform_gemini_extraction_success()
    # test_perform_text_extraction_failure()
