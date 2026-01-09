REQUIRED_FIELDS = []
VALID_GEMINI_MODELS = [
    "gemini-2.0-flash-lite",
    "projects/{GEMINI_PROJECT_NUMBER}/locations/us-central1/endpoints/{GEMINI_ENDPOINT_NUMBER}",
]
NORMALIZED_FIELDS = []
ADDRESSES_TO_PARSE = []
# Document classes as defined by a custom splitter that need to be extracted through the extraction processor
EXTRACTION_DOCUMENT_TYPES = ["Purchase_Order"]


STRUCTURED_QUERIES = {
    "DELIVERY_INSTRUCTIONS_EXTRACTION": {
        "fields": ["customer_notes_flag"],
        "multimodal": True,
        # "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', 'Job', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata.",
        # "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata. (8) If no valid delivery notes are found, return an empty list instead of extracting incorrect or irrelevant information.",
        "system_instructions": "Extract relevant delivery notes from the purchase order document while ensuring that: (1) Headers in the top 1/3 of the page are ignored. (2) Information from tables in the middle or bottom 2/3 of the page is captured. (3) Notes appear either as a separate section labeled 'Notes' or within sparsely populated table rows. (4) Delivery instructions appear explicitly as 'Delivery Location' entries within the table or under a 'Delivery Instructions / Comments' section. (5) Text spanning multiple lines is fully extracted. (6) Ignore any fields that are explicitly labeled as 'Delivery Date', 'Date Ordered', 'Ship To', 'Vendor', 'Purchase Order No.', 'Job Name', 'Delivery Location', 'Stocking Method', 'Urgency', 'Onsite Contact', 'Requested By', 'Subtotal', 'Tax', or any other structured metadata fields. (7) Delivery notes should contain descriptive or instructional content, not just numerical values, dates, addresses, or standard order metadata. (8) If no valid delivery notes are found, return an empty list instead of extracting incorrect or irrelevant information.",
        "examples": [
            {
                "input": "PURCHASE ORDER\nVendor: FBM\nJob Name: SGHNC\nSHIP TO: 5555 Grossmont Center Dr. La Mesa, 91942\nDate Ordered: 6/25/24\nTable:\nITEM # | QTY. / UNIT | TRADE / PHASE | DESCRIPTION | UNIT PRICE | AREA / LABEL | RECVD\n1 | 8 | 1201 | Single Story 111B walls | - | - | -\nDelivery Instructions / Comments:\nLayton Construction Site – Call Manny Valdivia Before Arrival to Coordinate Delivery Area.\nEnter off Center Dr. – DO NOT ENTER HOSPITAL DRIVEWAY AREAS",
                "output": {
                    "customer_notes_flag": [
                        "Single Story 111B walls",
                        "Layton Construction Site - Call Manny Valdivia Before Arrival to Coordinate Delivery Area.",
                        "Enter off Center Dr. - DO NOT ENTER HOSPITAL DRIVEWAY AREAS",
                    ]
                },
            },
            {
                "input": "PURCHASE ORDER\nVendor: Raymond-San Diego Inc.\nSHIP TO: FOOD HALL\nDate Ordered: 4/20/2022\nNotes: TRAILER 'C', TEMP DOOR\nTable:\nItem Code | Cost Code | Description | Unit Size | Order Qty | Unit Price | Extended\n1 | DOORFRAMEACC | 000931 | DOOR AND FRAME ACCESSORIES | 1.00 EA | 1.00 EA | 60.0000 | 60.00\nDelivery Location: 54A 30 BRN HEADER\n2 | DOORFRAMEACC | 000931 | DOOR AND FRAME ACCESSORIES | 1.00 EA | 1.00 EA | 180.0000 | 180.00\nDelivery Location: 54A 70 BRN 340 RV TS",
                "output": {
                    "customer_notes_flag": [
                        "TRAILER 'C'",
                        "TEMP DOOR",
                        "54A 30 BRN HEADER",
                        "54A 70 BRN 340 RV TS",
                    ]
                },
            },
            {
                "input": "PURCHASE ORDER\nVendor: ABC Supplies\nPurchase Order No.: 567890\nDate Ordered: 6/10/2024\nShip To: 789 Industrial Rd, Houston, TX\nDelivery Date: 6/15/2024\nTable:\nITEM # | DESCRIPTION | UNIT PRICE | QTY\n1 | Steel Beams | $100.00 | 50",
                "output": {"customer_notes_flag": []},
            },
            {
                "input": 'PURCHASE ORDER\nVendor: GEORGE M. RAYMOND CO.-NEVADA\nShip To: GMR LAS VEGAS WAREHOUSE, 6435 S VALLEY VIEW BLVD, LAS VEGAS, NV 89118\nDate Ordered: 8/22/2024\nDelivery Date: 8/23/2024\nDelivery Location: Warehouse\nNotes:\n\nTable:\nItem Code | Cost Code | Description | Unit Size | Order Qty | Unit Price | Extended\n1 | DUR053 | 000902 | 5/8" CEMENT BOARD DUROCK USG | 1.0490 MSF | 160.00 EA | 33.5680 | 5,370.88\n2 | XSM168P | 000902 | 5/8" MOLD GUARD FIREGUARD | 0.3690 MSF | 160.00 EA | 11.8080 | 1,889.28\n\nIMPORTANT!\nOur Order Number MUST appear on all invoices, packages, etc. No invoice will be paid without a receiver.',
                "output": {"customer_notes_flag": []},
            },
        ],
        "response_schema": {
            "type": "OBJECT",
            "properties": {
                "customer_notes_flag": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "An array of extracted delivery instructions from the document text.",
                }
            },
            "required": ["customer_notes_flag"],
        },
        "response_mime_type": "application/json",
        "input_prefix": "Document Data: ",
    },
}


# STRUCTURED_QUERIES = {
#     "ADDRESS_RESTRUCTURING": {
# "fields": ADDRESSES_TO_PARSE,
# "multi-modal": False,
# "config": {
#             "system_instructions": "You're being provided with an address. Please extract and structure the following fields: street_address, city, state, zip_code, and country. If any of these fields are not present in the address, please set them to 'None'. The output must be in JSON.",
#             "examples": [
#                 {
#                     "input": "123 Main St, San Francisco, CA 94105, USA",
#                     "output": {
#                         "street_address": "123 Main St",
#                         "city": "San Francisco",
#                         "state": "CA",
#                         "zip_code": "94105",
#                         "country": "USA",
#                     },
#                 },
#                 {
#                     "input": "789 Pine St, Hill Valley, CA 95420",
#                     "output": {
#                         "street_address": "789 Pine St",
#                         "city": "Hill Valley",
#                         "state": "CA",
#                         "zip_code": "95420",
#                         "country": "None",
#                     },
#                 },
#                 {
#                     "input": "hoboken, New Jersey",
#                     "output": {
#                         "street_address": "None",
#                         "city": "hoboken",
#                         "state": "NJ",
#                         "zip_code": "None",
#                         "country": "None",
#                     },
#                 },
#             ],
#             "response_schema": {
#                 "type": "ARRAY",
#                 "items": {
#                     "type": "OBJECT",
#                     "properties": {
#                         "street_address": {
#                             "type": "STRING",
#                             "description": "Specifies a property's location with a number and street name or PO BOX",
#                         },
#                         "city": {"type": "STRING"},
#                         "state": {
#                             "type": "STRING",
#                         },
#                         "zip_code": {"type": "STRING"},
#                         "country": {"type": "STRING"},
#                     },
#                     "required": [
#                         "street_address",
#                         "city",
#                         "state",
#                         "zip_code",
#                         "country",
#                     ],
#                 },
#             },
#             "response_mime_type": "application/json",
#             "input_prefix": "Text to Extract Entities From: ",
#         },
#     },
#     "DATE_RESTRUCTURING": {
#         "fields": NORMALIZED_FIELDS,
#         "multi-modal": False,
#         "config": {
#             "system_instructions": "You're being provided with an invoice. Please extract and structure the following fields: invoice date. If any of these fields are not present, please set them to 'None'. The output must be in JSON.",
#             # "docai_field_name": "invoice_date",
#             "examples": [
#                 {
#                     "input": "Hoboken Car Wash, Invoice Date: 2024-09-25, Amount: 1500.50, Invoice Number: INV-12345",
#                     "output": {
#                         "invoice_date": "2024-09-25",
#                     },
#                 },
#                 {
#                     "input": "Amount: $200, Invoice Number: INV-67890, Palmdale Oil Company, LLC",
#                     "output": {
#                         "invoice_date": "None",
#                     },
#                 },
#                 {
#                     "input": "StInvoice Date: 2024-09-30",
#                     "output": {
#                         "invoice_date": "2024-09-30",
#                     },
#                 },
#             ],
#             "response_schema": {
#                 "type": "OBJECT",
#                 "properties": {
#                     "invoice_date": {
#                         "type": "STRING",
#                         "description": "The date the invoice was issued. Ensure date format is returned as YYYY-MM-DD.",
#                     },
#                 },
#                 "required": ["invoice_date"],
#             },
#             "response_mime_type": "application/json",
#             "input_prefix": "Text to Extract Entities From: ",
#         },
#     },
#     "MISSING_INVOICE_DATE": {
#         "fields": ["invoice_date"],
#         "multi-modal": True,
#         "config": {
#             "system_instructions": "You're being provided with an invoice. Please extract and structure the following field: invoice date. If this field is not present, please set it to 'None'. The output must be in JSON.",
#             "examples": [
#                 {
#                     "input": "Hoboken Car Wash, Invoice Date: 2024-09-25, Amount: 1500.50, Invoice Number: INV-12345",
#                     "output": {
#                         "invoice_date": "2024-09-25",
#                     },
#                 },
#                 {
#                     "input": "Amount: $200, Invoice Number: INV-67890, Palmdale Oil Company, LLC",
#                     "output": {
#                         "invoice_date": "None",
#                     },
#                 },
#                 {
#                     "input": "StInvoice Date: 09/30/2024",
#                     "output": {
#                         "invoice_date": "09/30/2024",
#                     },
#                 },
#             ],
#             "response_schema": {
#                 "type": "OBJECT",
#                 "properties": {
#                     "invoice_date": {
#                         "type": "STRING",
#                         "description": "The date the invoice was issued",
#                     },
#                 },
#                 "required": ["invoice_date"],
#             },
#             "response_mime_type": "application/json",
#             "input_prefix": "Text to Extract Entities From: ",
#         },
#     },
# }
