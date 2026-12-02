# Izensphere LMS — Enterprise AI Assessment Intelligence Architecture

## 1. Architecture Overview

The Enterprise AI Assessment Intelligence Platform extends `lms/lms/ai/` while preserving all existing Ollama, OpenAI, Claude, and Gemini integrations, `LMS Question`, `LMS Quiz`, `AI Question Paper`, `AI Question Validation`, `Previous Year Paper Analysis`, and `AI Generation Log` DocTypes.

### Modules Added / Enhanced
- **Provider Capability Matrix** (`lms/lms/ai/provider_capabilities.py`): Separates `text_generation`, `vision_understanding`, `image_generation`, `embedding_generation`, and `answer_verification` capabilities per configured provider/model without assuming every model supports vision or image generation.
- **Multimodal Extractor** (`lms/lms/ai/multimodal_extractor.py`): Extracts page-numbered text and embedded images from PDF (`pypdf`), DOCX (`word/media/*`), PPTX (`ppt/media/*`), HTML (`<img>`), and EditorJS blocks, preserving full source provenance (`course`, `batch`, `chapter`, `lesson`, `document_name`, `page_number`, `image_id`, `image_url`).
- **Vision & Illustration Service** (`lms/lms/ai/vision_service.py`): Analyzes diagrams, flowcharts, charts, graphs, circuits, and code illustrations via vision-capable providers (`Gemini`, `OpenAI`, `Claude`, `Ollama` vision models) and optionally generates educational illustrations (`OpenAI` DALL-E 3).
- **Question Taxonomy & Blueprint Engine** (`lms/lms/ai/question_taxonomy.py`): Supports 17 question types, 6 independent Bloom's cognitive levels (`Remember`, `Understand`, `Apply`, `Analyse`, `Evaluate`, `Create`), 3 difficulty levels (`Easy`, `Medium`, `Hard`), and examination blueprint validation.
- **Enterprise Assessment & QA Service** (`lms/lms/ai/enterprise_assessment_service.py`): BM25 RAG retrieval for >100,000-word courses, duplicate stem filtering, independent QA checks (grounding score, visual-label consistency, explanation quality), and teacher academic review/publish workflow.
- **Image-Preserving PDF Export** (`lms/lms/ai/pdf_generator.py`): Embeds question `image_url` / `diagram_url` cleanly in both Question Paper and Answer Key PDFs.
- **Frontend Hub** (`frontend/src/pages/AI/AIAssessmentIntelligence.vue`, route `/ai-assessment/intelligence`): Multimodal preview, 17-type/Bloom quiz builder, Academic Review & QA queue, and Provider Capability Matrix.

## 2. Deployment & Configuration

1. Run database migrations (adds supporting fields to `LMS Question`, `AI Question Validation`, and `AI Question Paper` without altering existing data):
   ```bash
   bench --site izensphere.lms.com migrate
   ```
2. Build frontend assets:
   ```bash
   cd apps/lms/frontend && yarn build
   ```
3. Configure AI providers in **LMS Settings** or `site_config.json` (API keys stored encrypted on backend, never exposed to frontend JS).

## 3. Known Limitations
- `python-docx`, `python-pptx`, and `pytesseract` are not installed in the Python environment; DOCX/PPTX text and embedded image extraction uses Python's built-in `zipfile` + `xml.etree.ElementTree`, and visual understanding relies on configured Vision AI models rather than local Tesseract OCR.
- `weasyprint` is not installed; PDF generation uses Frappe's built-in `frappe.utils.pdf.get_pdf` (`wkhtmltopdf`) when generating PDF bytes.
