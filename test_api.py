import requests, json, os
from dotenv import load_dotenv

load_dotenv("backend/.env")
API_KEY = os.environ.get("GROQ_API_KEY", "")

url = "https://api.groq.com/openai/v1/chat/completions"
headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

# Test JSON mode — forces model to always output valid JSON
data = {
    "model": "openai/gpt-oss-20b",
    "messages": [{"role": "user", "content": """Analyse this fake contract snippet and return a JSON object with:
- overall_score (int 0-100)
- summary (string, 2 sentences)
- clauses (array of objects with: original, risk_level, category, plain_english, danger)

Contract: All disputes resolved by arbitration. Company can change terms anytime."""}],
    "max_tokens": 1000,
    "response_format": {"type": "json_object"},
}
r = requests.post(url, headers=headers, json=data, timeout=60)
resp = r.json()
print("finish_reason:", resp["choices"][0]["finish_reason"])
content = resp["choices"][0]["message"]["content"]
print("CONTENT:", content[:500])
# Verify it's valid JSON
parsed = json.loads(content)
print("PARSED OK:", list(parsed.keys()))
print("reasoning tokens:", resp["usage"]["completion_tokens_details"]["reasoning_tokens"])
print("total tokens:", resp["usage"]["completion_tokens"])
