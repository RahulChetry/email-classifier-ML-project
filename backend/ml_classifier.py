"""
Traditional ML Classifier
TF-IDF + Logistic Regression / Random Forest for email priority classification.
"""

import os
import re
import pickle
import string
import numpy as np
import pandas as pd
from pathlib import Path

from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.naive_bayes import MultinomialNB
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import (classification_report, accuracy_score,
                              precision_score, recall_score, f1_score,
                              confusion_matrix)

import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize

# Download NLTK data if not present
for resource in ['punkt', 'stopwords', 'wordnet', 'omw-1.4', 'punkt_tab']:
    try:
        nltk.data.find(f'tokenizers/{resource}' if 'punkt' in resource else
                       f'corpora/{resource}' if resource in ['stopwords', 'wordnet', 'omw-1.4'] else resource)
    except LookupError:
        nltk.download(resource, quiet=True)

BASE_DIR = Path(__file__).parent.parent
MODEL_DIR = BASE_DIR / 'backend' / 'models'
MODEL_DIR.mkdir(exist_ok=True)
MODEL_PATH = MODEL_DIR / 'email_classifier.pkl'
DATA_PATH = BASE_DIR / 'data' / 'training_data.csv'


class MLClassifier:
    """
    Traditional ML email classifier using TF-IDF + ensemble of models.
    Supports training, prediction, and incremental learning from user feedback.
    """

    IMPORTANT_KEYWORDS = [
        'urgent', 'immediate', 'critical', 'action required', 'deadline',
        'invoice', 'payment', 'alert', 'warning', 'security', 'breach',
        'meeting', 'interview', 'offer', 'contract', 'legal', 'compliance',
        'issue', 'error', 'failed', 'down', 'incident', 'emergency', 'asap',
        'please respond', 'requires your', 'mandatory', 'overdue', 'expir'
    ]

    def __init__(self):
        self.pipeline = None
        self.label_encoder = LabelEncoder()
        self.label_encoder.classes_ = np.array(['Important', 'Normal'])
        self.is_trained = False
        self.training_stats = {}
        self.lemmatizer = WordNetLemmatizer()
        try:
            self.stop_words = set(stopwords.words('english'))
        except Exception:
            self.stop_words = set()

        # Try to load existing model
        if MODEL_PATH.exists():
            self._load_model()
        else:
            self._build_and_train()

    # ── Text Preprocessing ─────────────────────────────────────────────────

    def preprocess_text(self, text: str) -> str:
        """Clean and normalize email text."""
        if not isinstance(text, str):
            text = str(text)

        text = text.lower()
        # Remove URLs
        text = re.sub(r'http\S+|www\S+', ' url ', text)
        # Remove email addresses
        text = re.sub(r'\S+@\S+', ' email ', text)
        # Remove numbers (keep context)
        text = re.sub(r'\b\d+\b', ' num ', text)
        # Remove punctuation
        text = text.translate(str.maketrans(string.punctuation, ' ' * len(string.punctuation)))
        # Tokenize
        try:
            tokens = word_tokenize(text)
        except Exception:
            tokens = text.split()
        # Lemmatize and remove stop words
        tokens = [
            self.lemmatizer.lemmatize(t)
            for t in tokens
            if t not in self.stop_words and len(t) > 2
        ]
        return ' '.join(tokens)

    def extract_features_text(self, email_dict: dict) -> str:
        """Combine subject + body into a single feature string."""
        subject = email_dict.get('subject', '')
        body = email_dict.get('body', '') or email_dict.get('body_preview', '')
        sender = email_dict.get('sender_domain', '')

        # Weight subject more (repeat it)
        combined = f"{subject} {subject} {subject} {sender} {body[:1000]}"
        return self.preprocess_text(combined)

    def has_urgent_keywords(self, text: str) -> bool:
        """Check if text contains urgency keywords."""
        text_lower = text.lower()
        return any(kw in text_lower for kw in self.IMPORTANT_KEYWORDS)

    # ── Model Building ─────────────────────────────────────────────────────

    def _build_pipeline(self):
        """Create the sklearn Pipeline."""
        tfidf = TfidfVectorizer(
            max_features=10000,
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=2,
            max_df=0.95,
            analyzer='word'
        )

        lr = LogisticRegression(
            C=1.0,
            max_iter=1000,
            class_weight='balanced',
            random_state=42
        )

        rf = RandomForestClassifier(
            n_estimators=100,
            class_weight='balanced',
            random_state=42,
            n_jobs=-1
        )

        # Soft-voting ensemble: LR + RF
        ensemble = VotingClassifier(
            estimators=[('lr', lr), ('rf', rf)],
            voting='soft'
        )

        pipeline = Pipeline([
            ('tfidf', tfidf),
            ('clf', ensemble)
        ])
        return pipeline

    def _build_and_train(self):
        """Load training data and train the model."""
        print("Training ML classifier...")
        try:
            df = pd.read_csv(DATA_PATH)
        except FileNotFoundError:
            print(f"Training data not found at {DATA_PATH}. Creating minimal dataset.")
            df = self._get_fallback_data()

        # Prepare text and labels
        df = df.dropna(subset=['subject', 'label'])
        df['text'] = df.apply(
            lambda row: self.preprocess_text(
                f"{row.get('subject', '')} {row.get('subject', '')} {row.get('body', '')}"
            ), axis=1
        )

        X = df['text'].values
        y = df['label'].values

        # Split
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        # Build and train
        self.pipeline = self._build_pipeline()
        self.pipeline.fit(X_train, y_train)

        # Evaluate
        y_pred = self.pipeline.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, pos_label='Important', zero_division=0)
        rec = recall_score(y_test, y_pred, pos_label='Important', zero_division=0)
        f1 = f1_score(y_test, y_pred, pos_label='Important', zero_division=0)

        self.training_stats = {
            'accuracy': round(float(acc), 4),
            'precision': round(float(prec), 4),
            'recall': round(float(rec), 4),
            'f1_score': round(float(f1), 4),
            'training_samples': len(X_train),
            'test_samples': len(X_test),
            'report': classification_report(y_test, y_pred, output_dict=True)
        }

        self.is_trained = True
        self._save_model()
        print(f"ML Classifier trained. Accuracy: {acc:.4f}, F1: {f1:.4f}")

    def _get_fallback_data(self):
        """Minimal fallback training data if CSV is missing."""
        samples = [
            {'subject': 'Urgent meeting today', 'body': 'Please attend urgent meeting', 'label': 'Important'},
            {'subject': 'Invoice overdue payment', 'body': 'Your invoice is overdue please pay', 'label': 'Important'},
            {'subject': 'Security alert breach', 'body': 'Unauthorized access detected action required', 'label': 'Important'},
            {'subject': 'Weekly newsletter deals', 'body': 'Check out this weeks top deals and offers', 'label': 'Normal'},
            {'subject': 'Recipe of the week', 'body': 'Try this amazing new pasta recipe tonight', 'label': 'Normal'},
            {'subject': 'New episode available', 'body': 'Watch the new episode of your favorite show', 'label': 'Normal'},
        ] * 20
        return pd.DataFrame(samples)

    # ── Persistence ────────────────────────────────────────────────────────

    def _save_model(self):
        """Save model to disk."""
        state = {
            'pipeline': self.pipeline,
            'training_stats': self.training_stats,
            'is_trained': self.is_trained
        }
        with open(MODEL_PATH, 'wb') as f:
            pickle.dump(state, f)

    def _load_model(self):
        """Load model from disk."""
        try:
            with open(MODEL_PATH, 'rb') as f:
                state = pickle.load(f)
            self.pipeline = state['pipeline']
            self.training_stats = state.get('training_stats', {})
            self.is_trained = state.get('is_trained', True)
            print("ML Classifier loaded from disk.")
        except Exception as e:
            print(f"Failed to load model: {e}. Retraining...")
            self._build_and_train()

    # ── Prediction ─────────────────────────────────────────────────────────

    def predict(self, email_input) -> dict:
        """
        Classify an email as Important or Normal.

        Args:
            email_input: dict with 'subject', 'body', etc.  OR plain text string

        Returns:
            dict with 'label', 'confidence', 'probabilities', 'keyword_flag'
        """
        if not self.is_trained or self.pipeline is None:
            self._build_and_train()

        if isinstance(email_input, str):
            text = self.preprocess_text(email_input)
            raw_text = email_input
        else:
            text = self.extract_features_text(email_input)
            raw_text = f"{email_input.get('subject', '')} {email_input.get('body', '')}"

        proba = self.pipeline.predict_proba([text])[0]
        classes = self.pipeline.classes_

        # Map class names to probabilities
        proba_dict = {cls: float(p) for cls, p in zip(classes, proba)}

        # Get predicted label
        pred_idx = np.argmax(proba)
        label = classes[pred_idx]
        confidence = float(proba[pred_idx])

        # Keyword boost: if keywords found but model says Normal, boost confidence
        keyword_flag = self.has_urgent_keywords(raw_text)
        if keyword_flag and label == 'Normal' and proba_dict.get('Important', 0) > 0.35:
            label = 'Important'
            confidence = max(confidence, proba_dict.get('Important', 0))

        return {
            'label': label,
            'confidence': round(confidence, 4),
            'probabilities': {
                'Important': round(proba_dict.get('Important', 0), 4),
                'Normal': round(proba_dict.get('Normal', 0), 4)
            },
            'keyword_flag': keyword_flag,
            'model': 'Traditional ML (TF-IDF + Ensemble)'
        }

    def predict_batch(self, emails: list) -> list:
        """Classify a list of emails."""
        return [self.predict(e) for e in emails]

    # ── Retraining ─────────────────────────────────────────────────────────

    def retrain_with_feedback(self, feedback_data: list):
        """
        Incrementally retrain with user feedback.

        Args:
            feedback_data: list of {'subject': ..., 'body': ..., 'label': ...}
        """
        try:
            # Load existing data
            df_existing = pd.read_csv(DATA_PATH)
        except Exception:
            df_existing = pd.DataFrame(columns=['subject', 'body', 'label'])

        # Append new feedback
        df_new = pd.DataFrame(feedback_data)
        df_combined = pd.concat([df_existing, df_new], ignore_index=True)
        df_combined.to_csv(DATA_PATH, index=False)

        # Delete old model and retrain
        if MODEL_PATH.exists():
            MODEL_PATH.unlink()
        self.is_trained = False
        self._build_and_train()
        return self.training_stats

    def get_stats(self) -> dict:
        """Return model training statistics."""
        return {
            'is_trained': self.is_trained,
            'stats': self.training_stats,
            'model_type': 'TF-IDF + Logistic Regression + Random Forest (Voting Ensemble)'
        }
