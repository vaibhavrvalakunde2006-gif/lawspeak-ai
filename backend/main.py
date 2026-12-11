from fastapi import FastAPI, Form, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path
import requests
import json
import re
import base64
import io
import pymupdf as fitz
from dotenv import load_dotenv
import os
import time

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = os.environ.get("GROQ_API_KEY", "YOUR_API_KEY_HERE")

# ── Tesseract setup (optional) ───────────────────────────────────────────────
try:
    import pytesseract
    from PIL import Image
    for path in [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        r"C:\Users\vaibh\AppData\Local\Programs\Tesseract-OCR\tesseract.exe",
    ]:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            break
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False


# ── JSON extraction helper ────────────────────────────────────────────────────
def _extract_json(raw: str) -> dict:
    """Robustly extract a JSON object from a model response."""
    text = raw.strip()

    # 1. Strip markdown fences ```json ... ``` or ``` ... ```
    fence = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    if fence:
        text = fence.group(1).strip()
    else:
        text = text.strip('`').strip()

    # 2. Find first { ... } block (skips any preamble text)
    brace = re.search(r'\{[\s\S]*\}', text)
    if brace:
        text = brace.group(0)

    # 3. Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 4. Remove control characters that break JSON parsers
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 5. Fix trailing commas before ] or } (common model mistake)
    text2 = re.sub(r',\s*([}\]])', r'\1', text)
    try:
        return json.loads(text2)
    except json.JSONDecodeError as e:
        raise ValueError(f"Could not parse AI response as JSON: {e}\n\nRaw: {raw[:300]}")


# ── Groq LLM call ────────────────────────────────────────────────────────────
def ask_groq(prompt: str) -> str:
    """
    Call openai/gpt-oss-20b (a reasoning model).
    It spends hidden reasoning tokens before writing the visible answer.
    We use max_tokens=6000 to give plenty of room for both.
    Do NOT use response_format=json_object — it causes json_validate_failed
    on reasoning models because they exhaust tokens on thinking first.
    """
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "openai/gpt-oss-20b",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 6000,  # reasoning model needs large budget
    }

    for attempt in range(3):
        try:
            response = requests.post(url, headers=headers, json=data, timeout=180)
            result = response.json()
        except Exception as exc:
            if attempt < 2:
                time.sleep(2)
                continue
            raise Exception(f"API request failed: {exc}")

        if "choices" in result:
            content = result["choices"][0]["message"]["content"]
            finish  = result["choices"][0].get("finish_reason", "")
            if finish == "length" and not content.strip():
                raise Exception("AI response was empty (token limit). Please try a shorter contract.")
            return content

        error_str = str(result).lower()
        if any(k in error_str for k in ("503", "high demand", "overloaded")):
            if attempt < 2:
                time.sleep(3)
                continue

        raise Exception(f"API error: {result}")

    raise Exception("API call failed after 3 attempts")


# ── Groq Vision call ──────────────────────────────────────────────────────────
def ask_groq_vision(image_b64: str, mime: str = "image/png") -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "qwen/qwen3.8-27b",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{image_b64}"},
                    },
                    {
                        "type": "text",
                        "text": (
                            "This is a page from a legal document. "
                            "Extract and return ALL visible text exactly as it appears. "
                            "Output only the extracted text, nothing else."
                        ),
                    },
                ],
            }
        ],
        # Keep well under Groq's 1000 OTPM limit for qwen/qwen3.8-27b on on_demand tier,
        # and disable reasoning tokens so the budget goes purely to extracted text.
        "max_tokens": 800,
        "reasoning_effort": "none",
    }

    result = {}
    for attempt in range(2):
        try:
            response = requests.post(url, headers=headers, json=data, timeout=45)
            try:
                result = response.json()
            except ValueError:
                raise Exception(f"Vision API returned HTTP {response.status_code}: {response.text[:200]}")
        except Exception as exc:
            if attempt < 1:
                time.sleep(2)
                continue
            raise Exception(f"Vision API request failed: {exc}")

        if "choices" in result:
            return result["choices"][0]["message"]["content"]

        err_msg = result.get("error", {}).get("message", "") if isinstance(result, dict) else ""
        # Permanent per-request limit violation won't succeed on retry
        if "exceed the enforced limit" in err_msg:
            break

        if attempt < 1:
            wait_s = 2.0
            if response.status_code == 429:
                retry_after = response.headers.get("retry-after")
                m = re.search(r"try again in\s+(\d+(?:\.\d+)?)s", err_msg, re.IGNORECASE)
                if retry_after and retry_after.replace(".", "", 1).isdigit():
                    wait_s = min(float(retry_after), 8.0)
                elif m:
                    wait_s = min(float(m.group(1)) + 0.5, 8.0)
                else:
                    wait_s = 5.0
            time.sleep(wait_s)

    raise Exception(f"Vision API error: {result}")


def _render_page_for_vision(page: fitz.Page) -> bytes:
    """Render a PDF page to a size-bounded JPEG suitable for Groq Vision OCR."""
    rect = page.rect
    max_dim = max(rect.width, rect.height, 1)
    scale = min(2.0, 1800.0 / max_dim)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return pix.tobytes("jpeg", jpg_quality=85)


# ── PDF text extraction — hybrid per-page 3-tier fallback ────────────────────
def extract_text_from_pdf(pdf_bytes: bytes) -> tuple[str, str]:
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")

    parts = []
    methods_used = []
    total_chars = 0
    vision_pages = 0

    try:
        for page_num, page in enumerate(pdf):
            if page_num >= 10 or total_chars >= 4000:
                break

            # Tier 1: PyMuPDF direct text on this page
            direct = page.get_text().strip()
            if len(direct) >= 50:
                parts.append(direct)
                total_chars += len(direct)
                if "direct" not in methods_used:
                    methods_used.append("direct")
                continue

            # Tier 2: Tesseract OCR on this scanned/image page (local)
            tess_done = False
            if TESSERACT_AVAILABLE:
                try:
                    mat = fitz.Matrix(300 / 72, 300 / 72)
                    pix = page.get_pixmap(matrix=mat, alpha=False)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    tess_text = pytesseract.image_to_string(img).strip()
                    if len(tess_text) >= 20:
                        parts.append(tess_text)
                        total_chars += len(tess_text)
                        if "tesseract" not in methods_used:
                            methods_used.append("tesseract")
                        tess_done = True
                except Exception:
                    pass
            if tess_done:
                continue

            # Tier 3: Groq Vision OCR fallback (Render / when Tesseract unavailable)
            if vision_pages >= 3:
                continue

            jpg_bytes = _render_page_for_vision(page)
            b64 = base64.b64encode(jpg_bytes).decode()
            try:
                page_text = ask_groq_vision(b64, "image/jpeg").strip()
            except Exception:
                # If earlier pages already yielded usable text, keep what we have
                if total_chars >= 100:
                    break
                raise

            vision_pages += 1
            if page_text:
                parts.append(page_text)
                total_chars += len(page_text)
                if "vision" not in methods_used:
                    methods_used.append("vision")
    finally:
        pdf.close()

    method = "+".join(methods_used) if methods_used else "none"
    return "\n".join(parts), method


# ── Image OCR ─────────────────────────────────────────────────────────────────
def extract_text_from_image(image_bytes: bytes, mime: str) -> tuple[str, str]:
    if TESSERACT_AVAILABLE:
        try:
            img = Image.open(io.BytesIO(image_bytes))
            text = pytesseract.image_to_string(img)
            if len(text.strip()) >= 50:
                return text, "tesseract"
        except Exception:
            pass

    b64 = base64.b64encode(image_bytes).decode()
    return ask_groq_vision(b64, mime), "vision"


# ── Text sanitizer ────────────────────────────────────────────────────────────
def _sanitize(text: str) -> str:
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', ' ', text)
    text = re.sub(r'[ \t]{3,}', '  ', text)
    return text.strip()


# ── Core analysis ─────────────────────────────────────────────────────────────
def run_analysis(text: str) -> dict:
    # Keep input short — the model is a reasoning model, reasoning uses tokens too
    text = _sanitize(text[:4000])

    prompt = (
        "You are LawSpeak, a contract danger detector.\n"
        "Analyse the following contract and identify up to 8 of the most important risky clauses.\n\n"
        "Return a JSON object with exactly these keys:\n"
        "- overall_score: integer 0-100 (100 = extremely dangerous)\n"
        "- summary: string, 2 sentences plain English summary of the biggest risks\n"
        "- clauses: array of objects, each with:\n"
        "    - original: short verbatim quote from the contract (max 15 words)\n"
        "    - risk_level: exactly one of RED, AMBER, or GREEN\n"
        "    - category: exactly one of forced_arbitration, data_sharing, auto_renewal, "
        "liability_waiver, unilateral_changes, payment, general\n"
        "    - plain_english: simple 1-sentence explanation (max 20 words)\n"
        "    - danger: 1-sentence explanation of the risk (max 20 words)\n\n"
        "Rules:\n"
        "RED = user loses major legal rights\n"
        "AMBER = concerning, user should be aware\n"
        "GREEN = fair and standard\n\n"
        "Contract:\n" + text
    )

    raw = ask_groq(prompt)

    result = _extract_json(raw)

    # Normalise the result to ensure required keys exist
    result.setdefault("overall_score", 50)
    result.setdefault("summary", "Analysis complete.")
    result.setdefault("clauses", [])
    return result


# ── Routes ────────────────────────────────────────────────────────────────────
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/health")
def health():
    return {"message": "LawSpeak is running", "tesseract": TESSERACT_AVAILABLE}


@app.get("/")
def home():
    landing_file = FRONTEND_DIR / "landing.html"
    if landing_file.exists():
        return FileResponse(landing_file)
    return {"message": "LawSpeak is running", "tesseract": TESSERACT_AVAILABLE}


@app.get("/landing.html")
def landing_page():
    return FileResponse(FRONTEND_DIR / "landing.html")


@app.get("/index.html")
@app.get("/app")
def app_page():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.post("/analyse")
def analyse_text(text: str = Form(...)):
    try:
        return run_analysis(text)
    except Exception as e:
        return {"error": str(e)}


@app.post("/analyse-pdf")
async def analyse_pdf(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        text, method = extract_text_from_pdf(contents)
        if len(text.strip()) < 20:
            return {"error": "Could not extract text from this PDF. Try the Image OCR tab if it is a scanned document."}
        result = run_analysis(text)
        result["ocr_method"] = method
        return result
    except Exception as e:
        return {"error": str(e)}


@app.post("/analyse-image")
async def analyse_image(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        fname = (file.filename or "").lower()
        if fname.endswith((".jpg", ".jpeg")):
            mime = "image/jpeg"
        elif fname.endswith(".webp"):
            mime = "image/webp"
        else:
            mime = "image/png"

        text, method = extract_text_from_image(contents, mime)
        if len(text.strip()) < 20:
            return {"error": "Could not extract text from this image."}
        result = run_analysis(text)
        result["ocr_method"] = method
        return result
    except Exception as e:
        return {"error": str(e)}
