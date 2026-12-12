# LawSpeak — Contract Danger Detector

LawSpeak is an AI-powered tool that automatically reads contracts, Terms of Service, NDAs, and rental agreements to spot dangerous or unfair legal clauses in seconds. It provides a plain English breakdown of every risky clause—free, instant, and with no lawyer needed!

## 🚀 Live Demo
**Try it out here:** [https://lawspeak.onrender.com/](https://lawspeak-ai.onrender.com/)

## 🛠️ Features
- **Instant Analysis:** Paste any legal text, upload a PDF, or scan a document image.
- **Risk Scoring:** Get a clear danger score from 0-100.
- **Plain English Translations:** Translates confusing legal jargon into simple sentences.
- **Clause Categorization:** Sorts risks into RED (dangerous), AMBER (concerning), and GREEN (fair).
- **Chrome Extension:** Automatically detects when you are viewing legal pages and analyzes them for you.

## 💻 Tech Stack
- **Backend:** Python, FastAPI, PyMuPDF (`pymupdf`), Tesseract OCR (optional)
- **Frontend:** Vanilla HTML, CSS, JavaScript (served directly by FastAPI)
- **AI Model:** Groq API (`openai/gpt-oss-20b` + `qwen/qwen3.8-27b` Vision OCR fallback)
- **Deployment:** Render Unified Web Service (`https://lawspeak.onrender.com/`) / Local unified server (`http://localhost:8000`)

## ⚙️ How to Run Locally

### Prerequisites
- Python 3.8+
- A Groq API Key

### Setup
1. Clone the repository:
   ```bash
   git clone https://github.com/vaibhavrvalakunde2006-gif/lawspeak-ai.git
   cd lawspeak-ai
   ```

2. Create a `.env` file in the `backend` folder and add your API key:
   ```env
   GROQ_API_KEY=your_actual_api_key_here
   ```

3. Start the project (all at one link):
   - On Windows, run the startup script:
     ```powershell
     .\start-lawspeak.ps1
     ```
   - **Alternatively**, start the unified server manually:
     ```bash
     cd backend
     pip install -r requirements.txt
     uvicorn main:app --reload --port 8000
     ```

4. Open http://localhost:8000 in your browser (landing page at `/`, analyzer app at `/index.html` or `/app`).

## 📦 Chrome Extension Setup
1. Open Google Chrome and go to chrome://extensions/.
2. Turn on **Developer mode** (top right corner).
3. Click **Load unpacked** and select the extension folder from this project.
4. The LawSpeak icon will now appear in your browser toolbar!

## 📜 License
MIT License
