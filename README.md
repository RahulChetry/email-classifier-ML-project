# 📧 MailMind AI — Email Priority Classifier

> **Classify Gmail emails as Important or Normal using Traditional ML + Google Gemini AI**

A complete, full-stack ML project featuring:
- 🤖 **Traditional ML** — TF-IDF + Logistic Regression + Random Forest ensemble  
- ✨ **GenAI (Gemini)** — Google Gemini 1.5 Flash with few-shot prompting  
- ⚖️ **Ensemble** — Weighted voting (40% ML + 60% GenAI)  
- 📊 **Premium Dashboard** — Dark-mode UI with analytics, charts, and active learning  
- 📬 **Gmail Integration** — OAuth2, real inbox emails, live classification  

---

## 🖥️ Dashboard Preview

```
┌─────────────────────────────────────────────────────────────┐
│  MailMind AI   │  Inbox                    🔍  [Connect]    │
│                │                                             │
│  📥 Inbox     │  [Total:30] [Important:12] [Normal:18]     │
│  ⭐ Important  │  ─────────────────────────────────────────  │
│  📧 Normal    │  ● DevOps Team    URGENT: Server down  ⭐   │
│  📊 Analytics │  ○ Newsletter     Weekly Tech Digest   📧   │
│  🔬 Classifier │  ● Google HR     Interview Confirmed  ⭐   │
│                │  ○ ShopNow       Flash Sale 60% off   📧   │
└─────────────────────────────────────────────────────────────┘
```

---

## 📋 Project Structure

```
email-classifier/
├── backend/
│   ├── app.py                  ← Flask API server
│   ├── gmail_auth.py           ← Gmail OAuth2
│   ├── gmail_fetcher.py        ← Email fetching & parsing
│   ├── ml_classifier.py        ← TF-IDF + Ensemble ML
│   ├── genai_classifier.py     ← Google Gemini classifier
│   ├── ensemble_classifier.py  ← Weighted voting ensemble
│   └── models/                 ← Saved model files (.pkl)
├── frontend/
│   ├── templates/index.html    ← Dashboard UI
│   └── static/
│       ├── css/style.css
│       └── js/app.js
├── data/
│   └── training_data.csv       ← 500 labeled email samples
├── credentials.json            ← ⚠️ You provide this
├── .env                        ← ⚠️ You create this
├── requirements.txt
└── run.py                      ← Entry point
```

---

## ⚙️ Setup Guide

### Step 1 — Install Python dependencies

```bash
pip install -r requirements.txt
```

---

### Step 2 — Get a Google Gemini API Key (FREE)

1. Go to **https://aistudio.google.com/apikey**
2. Sign in with your Google account
3. Click **"Create API Key"**
4. Copy the key

---

### Step 3 — Set up Gmail OAuth2 (one-time)

> This allows the app to read your Gmail inbox securely.

1. Go to **https://console.cloud.google.com/**
2. Click **"New Project"** → Name it `email-classifier` → Create
3. In the left menu, go to **APIs & Services → Library**
4. Search **"Gmail API"** → Enable it
5. Go to **APIs & Services → OAuth consent screen**
   - Choose **External** → Fill in App name: `MailMind AI`
   - Add your Gmail as a test user → Save
6. Go to **APIs & Services → Credentials**
   - Click **"Create Credentials" → "OAuth 2.0 Client IDs"**
   - Application type: **Desktop App**
   - Name: `MailMind` → Create
7. Click the **Download** icon (⬇️) on the created credential
8. Rename the downloaded file to **`credentials.json`**
9. Place it in the **project root folder** (same level as `run.py`)

---

### Step 4 — Create your `.env` file

Copy `.env.example` to `.env` and fill in your values:

```bash
copy .env.example .env
```

Edit `.env`:
```env
GEMINI_API_KEY=your_actual_gemini_api_key_here
FLASK_SECRET_KEY=any_random_string_here_12345
REDIRECT_URI=http://localhost:5000/auth/callback
MAX_EMAILS=50
```

---

### Step 5 — Run the application

```bash
python run.py
```

Open your browser: **http://localhost:5000**

---

## 🚀 Usage

### Option A — Connect Real Gmail
1. Click **"Connect Gmail"** in the dashboard
2. Sign in with Google → Allow access
3. Emails load automatically and get classified!

### Option B — Try Demo Mode (No Gmail needed)
1. Click **"Try Demo"** on the inbox page
2. See 5 sample emails classified by both ML and Gemini

### Option C — Test Any Email
1. Click **"Classifier"** in the sidebar
2. Enter subject, body, sender → Click **"Classify Email"**
3. See detailed results from both models + ensemble decision

---

## 🧠 How It Works

### Traditional ML Pipeline
```
Email Text
    ↓
Preprocessing (lowercase, strip HTML, lemmatize, remove stop words)
    ↓
TF-IDF Vectorization (10,000 features, unigrams + bigrams)
    ↓
Voting Ensemble:
  ├── Logistic Regression (C=1.0, balanced class weights)
  └── Random Forest (100 trees, balanced class weights)
    ↓
Keyword Boost (urgency keyword detection)
    ↓
Label + Confidence Score
```

### GenAI Pipeline (Gemini)
```
Email Text
    ↓
Prompt Engineering (system role + few-shot examples)
    ↓
Google Gemini 1.5 Flash API
    ↓
Structured JSON Response:
  - Classification (Important/Normal)
  - Confidence (0-1)
  - Reasoning (2-3 sentences)
  - Key Signals (detected urgency markers)
  - Urgency Level (high/medium/low)
```

### Ensemble Voting
```
ML Result  (40% weight)  →  Weighted probability for "Important"
Gemini     (60% weight)  →  Weighted probability for "Important"
                              ↓
                     Final threshold: 0.5
                              ↓
                    Important / Normal + Confidence
```

---

## 📊 Model Performance

Trained on 500 labeled emails (Important / Normal):

| Metric    | Score  |
|-----------|--------|
| Accuracy  | ~92%   |
| Precision | ~91%   |
| Recall    | ~93%   |
| F1 Score  | ~92%   |

> Performance improves with more labeled data. Use the feedback buttons (⭐/📧) to retrain!

---

## 🔄 Active Learning

The app supports **incremental retraining**:
1. Open any email in the detail panel
2. Click ⭐ (Important) or 📧 (Normal) to correct the label
3. The ML model **automatically retrains** with your feedback
4. Accuracy improves over time!

---

## 🛠️ API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Dashboard UI |
| GET | `/api/auth/status` | Check Gmail auth status |
| GET | `/auth/login` | Start Gmail OAuth flow |
| POST | `/auth/logout` | Disconnect Gmail |
| GET | `/api/emails` | Fetch + classify inbox emails |
| GET | `/api/emails/<id>` | Classify a single email |
| POST | `/api/classify` | Classify custom text |
| POST | `/api/feedback` | Submit label correction |
| POST | `/api/train` | Force model retraining |
| GET | `/api/stats` | Model stats & system status |
| GET | `/api/demo-classify` | Demo mode (no Gmail) |

---

## 🔒 Privacy & Security

- Gmail access is **read-only** (we never modify your emails)
- OAuth tokens are stored **locally** (`token.pickle`) — never sent anywhere
- Your email content is only sent to:
  - **Google Gemini API** (for classification) — if you've set a key
  - It is NOT stored anywhere else

---

## 🐛 Troubleshooting

**"credentials.json not found"**
→ Download it from Google Cloud Console (see Step 3)

**"GEMINI_API_KEY not set"**
→ Add your key to `.env` file (see Step 4)

**ML model training slowly on first run**
→ Normal — it downloads NLTK data and trains on 500 samples. Takes ~30 seconds once.

**Gmail OAuth error "redirect_uri_mismatch"**
→ Make sure your OAuth Client is type "Desktop App", not "Web Application"

**Port 5000 already in use**
→ Change port in `run.py`: `app.run(port=5001)`

---

## 📦 Dependencies

| Package | Purpose |
|---------|---------|
| `flask` | Web server & API |
| `google-auth-oauthlib` | Gmail OAuth2 |
| `google-api-python-client` | Gmail API |
| `google-generativeai` | Gemini API |
| `scikit-learn` | ML models, TF-IDF |
| `nltk` | Text preprocessing |
| `pandas / numpy` | Data handling |
| `chart.js` (CDN) | Analytics charts |
