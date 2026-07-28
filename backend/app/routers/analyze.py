"""
Analyze Router for the Legislative Intelligence Platform.

Provides two endpoints for document analysis:
    POST /v1/analyze         — Analyze raw text (JSON body)
    POST /v1/analyze/upload  — Analyze uploaded file (multipart/form-data, PDF/DOCX/TXT)

Both endpoints accept BYOK headers:
    X-LLM-Provider: groq | grok | openai | ollama
    X-LLM-Key: <user's api key>
"""

import logging
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, UploadFile

from backend.app.graph.analyzer_workflow import ainvoke_analyzer_pipeline
from backend.app.models.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    AnalyzerCitation,
    Violation,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Helper: parse file bytes to text ────────────────────────


async def _extract_text_from_upload(file: UploadFile) -> str:
    """
    Extract plain text from an uploaded file based on its content type.
    """
    content = await file.read()
    filename = file.filename or ""
    content_type = file.content_type or ""
    return _extract_text_from_bytes(content, filename, content_type)


def _extract_text_from_bytes(content: bytes, filename: str, content_type: str) -> str:
    """
    Extract plain text from bytes recursively (supports ZIP archives).
    """
    logger.info(
        f"Extracting text from: {filename} "
        f"({content_type}, {len(content)} bytes)"
    )

    # ── PDF ──────────────────────────────────────────────────
    if content_type == "application/pdf" or filename.lower().endswith(".pdf"):
        try:
            from io import BytesIO

            from pdfminer.high_level import extract_text as pdf_extract

            text = pdf_extract(BytesIO(content))
            if not text.strip():
                raise ValueError("PDF appears to be empty or image-based")
            logger.info(f"PDF parsed: {len(text)} characters")
            return text.strip()
        except ImportError:
            raise HTTPException(
                status_code=500,
                detail="pdfminer.six is required for PDF parsing. "
                "Install with: pip install pdfminer.six",
            )
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to parse PDF: {str(e)}. "
                "The file may be image-based or corrupted.",
            )

    # ── DOCX ─────────────────────────────────────────────────
    if (
        content_type
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        or filename.lower().endswith(".docx")
    ):
        try:
            from io import BytesIO

            import docx

            doc = docx.Document(BytesIO(content))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            text = "\n\n".join(paragraphs)
            if not text.strip():
                raise ValueError("DOCX appears to be empty")
            logger.info(f"DOCX parsed: {len(text)} characters, {len(paragraphs)} paragraphs")
            return text.strip()
        except ImportError:
            raise HTTPException(
                status_code=500,
                detail="python-docx is required for DOCX parsing. "
                "Install with: pip install python-docx",
            )
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to parse DOCX: {str(e)}",
            )

    # ── ZIP ──────────────────────────────────────────────────
    if content_type in ["application/zip", "application/x-zip-compressed"] or filename.lower().endswith(".zip"):
        try:
            import zipfile
            from io import BytesIO
            
            combined_text = []
            with zipfile.ZipFile(BytesIO(content)) as z:
                for file_info in z.infolist():
                    if file_info.is_dir() or file_info.filename.startswith('__MACOSX'):
                        continue
                        
                    ext = file_info.filename.lower().split('.')[-1]
                    if ext == "pdf":
                        ctype = "application/pdf"
                    elif ext == "docx":
                        ctype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    elif ext in ["txt", "md", "text"]:
                        ctype = "text/plain"
                    else:
                        continue # Skip unsupported internal files
                        
                    with z.open(file_info) as f:
                        file_bytes = f.read()
                        try:
                            extracted = _extract_text_from_bytes(file_bytes, file_info.filename, ctype)
                            if extracted:
                                combined_text.append(f"--- Document: {file_info.filename} ---\n{extracted}")
                        except Exception as e:
                            logger.warning(f"Failed to extract {file_info.filename} from zip: {e}")
                            
            if not combined_text:
                raise ValueError("ZIP archive contains no readable text/PDF/DOCX documents.")
            return "\n\n".join(combined_text)
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="Invalid ZIP archive.")

    # ── Plain Text / Markdown ────────────────────────────────
    if (
        content_type.startswith("text/")
        or filename.lower().endswith((".txt", ".md", ".text"))
    ):
        try:
            text = content.decode("utf-8")
            logger.info(f"Text file read: {len(text)} characters")
            return text.strip()
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=400,
                detail="File encoding is not UTF-8. Please re-save as UTF-8.",
            )

    # ── Unsupported format ───────────────────────────────────
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported file format: {content_type or filename}. "
        "Accepted formats: PDF, DOCX, TXT, MD, ZIP.",
    )


# ── Helper: build response from pipeline result ─────────────


def _build_response(result: dict) -> AnalyzeResponse:
    """Build an AnalyzeResponse from the raw pipeline output dict."""

    violations = []
    for v in result.get("violations", []):
        violations.append(
            Violation(
                act_id=v.get("act_id", "Unknown"),
                section=v.get("section", "Unknown"),
                section_title=v.get("section_title", ""),
                reason=v.get("reason", "No reason provided"),
                penalty=v.get("penalty", "Not specified"),
                authority=v.get("authority", "Not specified"),
                severity=v.get("severity", "major"),
                section_text_excerpt=v.get("section_text_excerpt", ""),
            )
        )

    citations = []
    for c in result.get("citations", []):
        citations.append(
            AnalyzerCitation(
                chunk_id=c.get("chunk_id", ""),
                section_id=c.get("section_id", ""),
                act_id=c.get("act_id", ""),
                section_number=c.get("section_number"),
                section_title=c.get("section_title"),
                relevance_score=c.get("relevance_score"),
            )
        )

    return AnalyzeResponse(
        summary=result.get("summary", ""),
        cause=result.get("cause", ""),
        parties=result.get("parties", []),
        violations=violations,
        recommended_actions=result.get("recommended_actions", []),
        overall_assessment=result.get("overall_assessment", ""),
        citations=citations,
        verified=result.get("verified", False),
        confidence_score=result.get("confidence_score", 0.0),
        processing_metadata=result.get("processing_metadata", {}),
    )


# ══════════════════════════════════════════════════════════════
# Endpoint 1: Analyze raw text (JSON body)
# ══════════════════════════════════════════════════════════════


@router.post("/analyze", response_model=AnalyzeResponse, tags=["Analyze"])
async def analyze_endpoint(
    request: AnalyzeRequest,
    x_llm_provider: Optional[str] = Header(None, alias="X-LLM-Provider"),
    x_llm_key: Optional[str] = Header(None, alias="X-LLM-Key"),
):
    """
    Analyze a legal document (raw text) for violations.

    Send the full document text in the JSON body. BYOK: include your
    API key and provider in the X-LLM-Provider and X-LLM-Key headers.
    """
    if not request.document_text:
        raise HTTPException(status_code=400, detail="document_text is required.")

    provider = x_llm_provider or "ollama"
    api_key = x_llm_key or ""

    # Validate API key for cloud providers
    if provider != "ollama" and not api_key:
        raise HTTPException(
            status_code=401,
            detail=f"API key required for provider '{provider}'. "
            "Set the X-LLM-Key header with your API key.",
        )

    try:
        result = await ainvoke_analyzer_pipeline(
            document_text=request.document_text,
            provider=provider,
            api_key=api_key,
        )
        return _build_response(result)

    except ValueError as e:
        # Auth failures, rate limits from LLM client
        logger.error(f"Analysis failed (ValueError): {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════
# Endpoint 2: Analyze uploaded file (multipart/form-data)
# ══════════════════════════════════════════════════════════════


@router.post("/analyze/upload", response_model=AnalyzeResponse, tags=["Analyze"])
async def analyze_upload_endpoint(
    file: UploadFile = File(..., description="PDF, DOCX, or TXT file to analyze"),
    x_llm_provider: Optional[str] = Header(None, alias="X-LLM-Provider"),
    x_llm_key: Optional[str] = Header(None, alias="X-LLM-Key"),
):
    """
    Analyze an uploaded legal document (PDF, DOCX, TXT) for violations.

    Upload the file as multipart/form-data. BYOK: include your API key
    and provider in the X-LLM-Provider and X-LLM-Key headers.
    """
    provider = x_llm_provider or "ollama"
    api_key = x_llm_key or ""

    # Validate API key for cloud providers
    if provider != "ollama" and not api_key:
        raise HTTPException(
            status_code=401,
            detail=f"API key required for provider '{provider}'. "
            "Set the X-LLM-Key header with your API key.",
        )

    # Validate file size (max 10 MB)
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail="File too large. Maximum size is 10 MB.",
        )
    # Reset file position for extraction
    await file.seek(0)

    # Extract text from uploaded file
    document_text = await _extract_text_from_upload(file)

    if not document_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Could not extract any text from the uploaded file.",
        )

    try:
        result = await ainvoke_analyzer_pipeline(
            document_text=document_text,
            provider=provider,
            api_key=api_key,
        )
        return _build_response(result)

    except ValueError as e:
        logger.error(f"Analysis (upload) failed (ValueError): {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Analysis (upload) failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
