#!/bin/bash

# Activate the virtual environment
source venv/bin/activate

echo "=============================================="
echo "Starting Ingestion Pipeline for all Acts"
echo "=============================================="

# Act 1: Companies Act 2013
# --recreate on the FIRST act wipes the Qdrant collection clean,
# ensuring no stale vectors from previous partial runs remain.
echo "Ingesting Companies Act 2013 (with --recreate)..."
python ingestion/run_ingestion.py --file data/companies_act_2013.md --act-name "Companies Act 2013" --year 2013 --act-id companies_act_2013 --recreate

# Act 2: Consumer Protection Act 2019
# No --recreate — appends to the freshly created collection
echo "Ingesting Consumer Protection Act 2019..."
python ingestion/run_ingestion.py --file data/consumer_protection_act_2019.md --act-name "Consumer Protection Act 2019" --year 2019 --act-id consumer_protection_act_2019

# Act 3: IT Act 2000
echo "Ingesting IT Act 2000..."
python ingestion/run_ingestion.py --file data/it_act_2000.md --act-name "Information Technology Act 2000" --year 2000 --act-id it_act_2000

echo "=============================================="
echo "All ingestion processes complete!"
echo "=============================================="
