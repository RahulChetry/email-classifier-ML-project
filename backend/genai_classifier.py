"""
GenAI Classifier using Google Gemini
Zero-shot + few-shot email priority classification with structured reasoning.
"""

import os
import json
import time
from dotenv import load_dotenv

load_dotenv()

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')


def _configure_genai():
    """Configure the Gemini API client."""
    if not GENAI_AVAILABLE:
        raise ImportError("google-generativeai package is not installed.")
    if not GEMINI_API_KEY or GEMINI_API_KEY == 'your_gemini_api_key_here':
        raise ValueError(
            "GEMINI_API_KEY is not set. Please add it to your .env file. "
            "Get a free key at: https://aistudio.google.com/apikey"
        )
    genai.configure(api_key=GEMINI_API_KEY)


# Few-shot examples for the prompt
FEW_SHOT_EXAMPLES = """
Examples:

Email 1:
Subject: URGENT: Production server is down
Body: Our production database is completely down. Customers cannot access the app. Revenue loss is approximately $5,000/hour. Need all engineers on deck immediately.
Classification: Important
Reasoning: Critical business impact, immediate financial loss, urgent action required from multiple people.
Confidence: 0.98

Email 2:
Subject: Weekly Newsletter - Top Tech Stories
Body: Hey there! Here are this week's most popular articles in technology, AI, and software development. Curated just for you!
Classification: Normal
Reasoning: Informational newsletter with no immediate action required, low urgency, promotional content.
Confidence: 0.95

Email 3:
Subject: Invoice #4521 - Payment Overdue
Body: This is a reminder that your invoice for $2,340 is now 30 days overdue. Please process payment immediately to avoid service suspension.
Classification: Important
Reasoning: Financial obligation with deadline, service suspension threat, requires prompt action.
Confidence: 0.96

Email 4:
Subject: Flash Sale - 50% off today only!
Body: Don't miss out! Shop our biggest sale of the year. 50% off everything for the next 24 hours. Free shipping on orders over $50.
Classification: Normal
Reasoning: Promotional marketing email, no personal urgency, generic offer to all subscribers.
Confidence: 0.97
"""

CLASSIFICATION_PROMPT = """You are an expert email priority classifier. Your task is to classify emails as either "Important" or "Normal".

CLASSIFICATION CRITERIA:
- **Important**: Emails that require immediate attention or action. This includes:
  * Work/business critical emails (meetings, deadlines, approvals needed)
  * Financial matters (invoices, payments, contracts)
  * Security alerts, legal notices, compliance issues
  * Personal urgent matters (medical, legal, family)
  * System/technical alerts affecting operations
  * Direct requests from colleagues, managers, clients

- **Normal**: Emails that are informational or non-urgent. This includes:
  * Newsletters, marketing emails, promotions
  * Social media notifications
  * Automated digests and summaries
  * Entertainment recommendations
  * General informational updates with no action needed

{few_shot_examples}

Now classify this email:

From: {sender}
Subject: {subject}
Body: {body}

Respond in this EXACT JSON format (no markdown, no extra text):
{{
  "classification": "Important" or "Normal",
  "confidence": 0.0 to 1.0,
  "reasoning": "2-3 sentence explanation of why",
  "key_signals": ["signal1", "signal2", "signal3"],
  "urgency_level": "high" or "medium" or "low",
  "action_required": true or false
}}"""


class GenAIClassifier:
    """
    Email classifier using Google Gemini API.
    Uses zero-shot + few-shot prompting for accurate classification.
    """

    def __init__(self):
        self.model = None
        self.is_available = False
        self._initialize()

    def _initialize(self):
        """Initialize the Gemini model."""
        try:
            _configure_genai()
            self.model = genai.GenerativeModel(
                model_name='gemini-3.5-flash'
            )
            self.is_available = True
            print("GenAI Classifier (Gemini) initialized successfully.")
        except Exception as e:
            print(f"GenAI Classifier not available: {e}")
            self.is_available = False

    def _build_prompt(self, email_dict: dict) -> str:
        """Build the classification prompt."""
        subject = email_dict.get('subject', '(No Subject)')
        body = email_dict.get('body', '') or email_dict.get('body_preview', '') or email_dict.get('snippet', '')
        sender = email_dict.get('sender', 'Unknown')

        # Truncate body to avoid token limits
        body_truncated = body[:1500] if len(body) > 1500 else body

        return CLASSIFICATION_PROMPT.format(
            few_shot_examples=FEW_SHOT_EXAMPLES,
            sender=sender,
            subject=subject,
            body=body_truncated
        )

    def _parse_response(self, response_text: str) -> dict:
        """Parse Gemini's JSON response."""
        try:
            import re
            # Extract JSON block between the first '{' and the last '}'
            match = re.search(r'(\{.*\})', response_text, re.DOTALL)
            if match:
                text = match.group(1)
            else:
                text = response_text.strip()

            data = json.loads(text, strict=False)

            # Validate and normalize
            label = data.get('classification', 'Normal')
            if label not in ('Important', 'Normal'):
                label = 'Normal'

            confidence = float(data.get('confidence', 0.5))
            confidence = max(0.0, min(1.0, confidence))

            return {
                'label': label,
                'confidence': round(confidence, 4),
                'reasoning': data.get('reasoning', 'No reasoning provided.'),
                'key_signals': data.get('key_signals', []),
                'urgency_level': data.get('urgency_level', 'low'),
                'action_required': bool(data.get('action_required', False)),
                'model': 'Google Gemini 3.5 Flash'
            }
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            print("=" * 60)
            print("GEMINI JSON PARSE ERROR:", e)
            print("RAW RESPONSE:", repr(response_text))
            try:
                print("CLEANED TEXT:", repr(text))
            except NameError:
                pass
            print("=" * 60)
            # Fallback: try to extract label from text
            text_lower = response_text.lower()
            if 'important' in text_lower:
                label = 'Important'
                conf = 0.65
            else:
                label = 'Normal'
                conf = 0.65

            return {
                'label': label,
                'confidence': conf,
                'reasoning': f'Classified based on text analysis (JSON parse failed: {e})',
                'key_signals': [],
                'urgency_level': 'medium',
                'action_required': label == 'Important',
                'model': 'Google Gemini 3.5 Flash'
            }

    def predict(self, email_dict: dict, retries: int = 2) -> dict:
        """
        Classify a single email using Gemini.

        Args:
            email_dict: Email data dict with subject, body, sender
            retries: Number of retry attempts on failure

        Returns:
            Classification result dict
        """
        if not self.is_available:
            return {
                'label': 'Unknown',
                'confidence': 0.0,
                'reasoning': 'GenAI classifier not available. Please set GEMINI_API_KEY in .env file.',
                'key_signals': [],
                'urgency_level': 'low',
                'action_required': False,
                'model': 'Google Gemini (unavailable)',
                'error': 'API key not configured'
            }

        prompt = self._build_prompt(email_dict)

        for attempt in range(retries + 1):
            try:
                response = self.model.generate_content(prompt)
                result = self._parse_response(response.text)
                result['probabilities'] = {
                    'Important': result['confidence'] if result['label'] == 'Important'
                                 else round(1 - result['confidence'], 4),
                    'Normal': result['confidence'] if result['label'] == 'Normal'
                              else round(1 - result['confidence'], 4)
                }
                return result

            except Exception as e:
                error_msg = str(e)
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))  # Exponential backoff
                    continue
                else:
                    return {
                        'label': 'Error',
                        'confidence': 0.0,
                        'reasoning': f'Gemini API error: {error_msg}',
                        'key_signals': [],
                        'urgency_level': 'unknown',
                        'action_required': False,
                        'model': 'Google Gemini 3.5 Flash',
                        'error': error_msg,
                        'probabilities': {'Important': 0.0, 'Normal': 0.0}
                    }

    def predict_batch(self, emails: list, delay: float = 0.5) -> list:
        """
        Classify multiple emails with rate limiting.

        Args:
            emails: List of email dicts
            delay: Seconds to wait between API calls
        """
        results = []
        for i, email in enumerate(emails):
            result = self.predict(email)
            results.append(result)
            if i < len(emails) - 1:
                time.sleep(delay)  # Rate limiting
        return results

    def get_status(self) -> dict:
        """Return API status information."""
        return {
            'available': self.is_available,
            'model': 'gemini-3.5-flash',
            'api_key_set': bool(GEMINI_API_KEY and GEMINI_API_KEY != 'your_gemini_api_key_here')
        }
