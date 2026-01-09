#!/bin/bash


# # Get the schemas of all the tables 
# bq show --format=json po_extractions_dev.lines | jq '.schema.fields' > schemas/lines.json
# bq show --format=json po_extractions_dev.header | jq '.schema.fields' > schemas/header.json
# bq show --format=json po_extractions_dev.parent_pdf_metadata_api | jq '.schema.fields' > schemas/parent_pdf_metadata_api.json
# bq show --format=json po_extractions_dev.parent_pdf_metadata_cf | jq '.schema.fields' > schemas/parent_pdf_metadata_cf.json
# bq show --format=json po_extractions_dev.child_pdf_metadata | jq '.schema.fields' > schemas/child_pdf_metadata.json

# Set the ENV environment variable to dev
export ENV=dev

# Install required Python packages
pip install -r requirements.txt

# Run the build_tables.py script
python build_tables.py