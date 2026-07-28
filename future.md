# Case Bundles Backend Architecture

## Overview
Currently, the "Case Bundles" feature on the frontend is a stateless analyzer that processes a single document via the `/v1/analyze/upload` endpoint and does not retain the document for future chat queries.

To implement true "Case Bundles" (similar to ChatGPT Projects), we need a persistent backend subsystem that segments document embeddings per project.

## 1. Database Schema Additions
We will need to add new SQLAlchemy models to `db_models.py` to track the state:
- `Bundle`: Represents a user project (id, name, created_at)
- `BundleDocument`: Represents an uploaded file within a bundle (id, bundle_id, filename, status, text_content)
- `BundleChat`: Represents chat history scoped to a specific bundle.

## 2. Qdrant Vector Segmentation
Currently, all vectors are stored in the `legal_chunks` collection representing Indian legislation. 
We must separate user-uploaded Case Bundle documents:
- **New Collection**: Create a separate collection like `bundle_chunks`.
- **Payload Tagging**: Every chunk embedded from a Case Bundle document MUST include `{"bundle_id": "<ID>"}` in its payload.
- **Filtering**: The LangGraph retrieval node will execute semantic search against *both* the main `legal_chunks` and the `bundle_chunks` collection, but the search on `bundle_chunks` must be strictly filtered by `bundle_id` to prevent cross-contamination of user data.

## 3. Endpoints to Build
- `POST /v1/bundles` - Create a new bundle
- `POST /v1/bundles/{bundle_id}/upload` - Upload, parse (PDF/DOCX/TXT/ZIP), chunk, and embed a document into the bundle.
- `GET /v1/bundles/{bundle_id}` - Retrieve bundle state.
- `POST /v1/bundles/{bundle_id}/chat` - Query the bundle context + legislation using the LangGraph reasoning pipeline.
