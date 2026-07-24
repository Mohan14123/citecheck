#!/bin/bash

# Exit on error
set -e

echo "==========================================================="
echo "   Legislative Intelligence Platform - Demo Seeder"
echo "==========================================================="

# Check if docker-compose is running
if ! docker info > /dev/null 2>&1; then
  echo "❌ Docker is not running. Please start Docker and try again."
  exit 1
fi

echo "1. Starting infrastructure services (PostgreSQL, Qdrant, Neo4j)..."
docker-compose up -d

echo "Waiting for services to be ready (10 seconds)..."
sleep 10

echo "2. Setting up Python virtual environment..."
cd backend
if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
source venv/bin/activate
pip install -r requirements.txt > /dev/null 2>&1

echo "3. Running database migrations..."
alembic upgrade head

echo "4. Ingesting sample data (Information Technology Act, 2000)..."
if [ ! -f "../data/raw/IT_Act_2000.pdf" ]; then
  echo "⚠️  Sample PDF not found at data/raw/IT_Act_2000.pdf. Skipping ingestion."
else
  python ingestion/run_ingestion.py \
    --file ../data/raw/IT_Act_2000.pdf \
    --act-id "it_act_2000" \
    --act-name "Information Technology Act, 2000" \
    --year 2000
  echo "✓ Data ingested successfully."
fi

echo "==========================================================="
echo "   Demo Setup Complete!"
echo "==========================================================="
echo ""
echo "To start the backend server:"
echo "  cd backend && source venv/bin/activate && uvicorn app.main:app --reload"
echo ""
echo "To start the frontend:"
echo "  cd frontend && npm install && npm run dev"
echo "==========================================================="
