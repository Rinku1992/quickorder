#!/bin/bash

# Set the ENV environment variable to prod
export ENV=prod

# Install required Python packages
pip install -r requirements.txt

# Run the build_tables.py script
python build_tables.py