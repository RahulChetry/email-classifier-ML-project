from flask import Flask, jsonify, redirect, request, render_template, session
from flask_cors import CORS
from dotenv import load_dotenv
from pathlib import Path
import traceback
import os
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()

app = Flask(
    __name__,
    template_folder='../frontend/templates',
    static_folder='../frontend/static'
)

app.secret_key = os.getenv(
    'FLASK_SECRET_KEY',
    'dev-secret-key'
)

CORS(app)

MAX_EMAILS = int(os.getenv('MAX_EMAILS', 100))

# Lazy loaded classifiers
_ml_clf = None
_genai_clf = None
_ensemble_clf = None


# =========================================================
# CLASSIFIERS
# =========================================================

def get_ml_classifier():
    global _ml_clf

    if _ml_clf is None:
        from backend.ml_classifier import MLClassifier
        _ml_clf = MLClassifier()

    return _ml_clf


def get_genai_classifier():
    global _genai_clf

    if _genai_clf is None:
        from backend.genai_classifier import GenAIClassifier
        _genai_clf = GenAIClassifier()

    return _genai_clf


def get_ensemble_classifier():
    global _ensemble_clf

    if _ensemble_clf is None:
        from backend.ensemble_classifier import EnsembleClassifier
        _ensemble_clf = EnsembleClassifier()

    return _ensemble_clf


# =========================================================
# HOME
# =========================================================

@app.route('/')
def index():
    return render_template('index.html')


# =========================================================
# AUTH ROUTES
# =========================================================

@app.route('/auth/login')
def auth_login():
    try:
        from backend.gmail_auth import get_authorization_url

        auth_url, code_verifier = get_authorization_url()
        session['code_verifier'] = code_verifier

        return redirect(auth_url)

    except Exception as e:
        return jsonify({
            'error': str(e)
        }), 500


@app.route('/auth/callback')
def auth_callback():
    try:
        code = request.args.get('code')

        if not code:
            return redirect('/?auth=failed')

        from backend.gmail_auth import exchange_code_for_token

        code_verifier = session.get('code_verifier')
        exchange_code_for_token(code, code_verifier)

        return redirect('/?auth=success')

    except Exception as e:
        print(e)

        return redirect(
            f'/?auth=failed&reason={str(e)}'
        )


@app.route('/auth/logout', methods=['POST'])
def auth_logout():
    try:
        from backend.gmail_auth import revoke_credentials

        revoke_credentials()

        return jsonify({
            'success': True
        })

    except Exception as e:
        return jsonify({
            'error': str(e)
        }), 500


@app.route('/api/auth/status')
def auth_status():
    try:
        from backend.gmail_auth import (
            is_authenticated,
            load_credentials
        )
        from backend.gmail_fetcher import get_user_email

        authenticated = is_authenticated()
        user_email = get_user_email() if authenticated else ''

        return jsonify({
            'authenticated': authenticated,
            'credentials_file_exists': Path('credentials.json').exists(),
            'user_email': user_email
        })

    except Exception as e:
        return jsonify({
            'authenticated': False,
            'error': str(e)
        }), 500


# =========================================================
# EMAIL ROUTES
# =========================================================

@app.route('/api/emails')
def get_emails():

    try:
        from backend.gmail_auth import is_authenticated

        if not is_authenticated():
            return jsonify({
                'error': 'Not authenticated',
                'requires_auth': True
            }), 401

        from backend.gmail_fetcher import fetch_emails

        max_results = min(
            int(request.args.get('max', 20)),
            MAX_EMAILS
        )

        query = request.args.get('query', '')
        use_genai = request.args.get('genai', '0') == '1'

        emails = fetch_emails(
            max_results=max_results,
            query=query
        )

        classified = []

        for email in emails:

            ml_clf = get_ml_classifier()
            ml_result = ml_clf.predict(email)

            email['classification'] = {
                'ml': ml_result
            }

            email['final_label'] = ml_result['label']
            email['final_confidence'] = ml_result['confidence']

            if use_genai:
                try:
                    genai_clf = get_genai_classifier()

                    if genai_clf.is_available:

                        genai_result = genai_clf.predict(email)
                        ensemble_clf = get_ensemble_classifier()
                        ensemble = ensemble_clf.combine(
                            ml_result,
                            genai_result
                        )

                        email['classification']['genai'] = genai_result
                        email['classification']['ensemble'] = ensemble

                        email['final_label'] = ensemble['label']
                        email['final_confidence'] = ensemble['confidence']

                except Exception as e:
                    email['classification']['genai_error'] = str(e)

            classified.append(email)

        return jsonify({
            'emails': classified,
            'total': len(classified),
            'important_count': sum(
                1 for e in classified
                if e['final_label'] == 'Important'
            ),
            'normal_count': sum(
                1 for e in classified
                if e['final_label'] == 'Normal'
            )
        })

    except Exception as e:
        traceback.print_exc()

        return jsonify({
            'error': str(e)
        }), 500


@app.route('/api/emails/<email_id>/classify')
def classify_single_email(email_id):
    try:
        from backend.gmail_auth import is_authenticated
        if not is_authenticated():
            return jsonify({'error': 'Not authenticated'}), 401

        from backend.gmail_fetcher import fetch_email_by_id
        email = fetch_email_by_id(email_id)
        if not email:
            return jsonify({'error': 'Email not found'}), 404

        ml_clf = get_ml_classifier()
        genai_clf = get_genai_classifier()
        ensemble_clf = get_ensemble_classifier()

        ml_result = ml_clf.predict(email)
        genai_result = genai_clf.predict(email)
        ensemble = ensemble_clf.combine(ml_result, genai_result)

        email['classification'] = {
            'ml': ml_result,
            'genai': genai_result,
            'ensemble': ensemble
        }

        email['final_label'] = ensemble['label']
        email['final_confidence'] = ensemble['confidence']

        return jsonify(email)

    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/demo-classify')
def demo_classify():

    samples = [
        {
            'subject': 'URGENT: Production database crash - all hands on deck',
            'body': 'The production database instance has encountered a fatal error and is down. Active user sessions are dropping. We need all backend engineers on the emergency bridge immediately.',
            'sender': 'alerts@company.com',
            'sender_name': 'Company DevOps Alerts',
            'sender_domain': 'company.com',
            'id': 'demo_1',
            'date': 'May 28, 2026 22:15',
            'is_unread': True,
            'is_starred': True
        },
        {
            'subject': 'Invoice #4521 - Overdue Payment Reminder',
            'body': 'Dear Customer, your invoice #4521 for $2,340 is now 30 days overdue. Please process payment immediately to avoid service suspension and late fees. Contact billing@vendor.com with questions.',
            'sender': 'billing@vendor.com',
            'sender_name': 'Vendor Billing Dept',
            'sender_domain': 'vendor.com',
            'id': 'demo_2',
            'date': 'May 28, 2026 14:30',
            'is_unread': True,
            'is_starred': False
        },
        {
            'subject': 'Weekly Tech Digest — Top Stories This Week',
            'body': 'Hey there! Here are this week\'s most popular articles in technology, AI, and software development. Curated just for you! Unsubscribe at any time.',
            'sender': 'newsletter@techdigest.io',
            'sender_name': 'Tech Digest',
            'sender_domain': 'techdigest.io',
            'id': 'demo_3',
            'date': 'May 27, 2026 09:00',
            'is_unread': False,
            'is_starred': False
        },
        {
            'subject': '🔥 Flash Sale - 50% off today only!',
            'body': 'Don\'t miss out! Shop our biggest sale of the year. 50% off everything for the next 24 hours. Free shipping on orders over $50. Use code FLASH50 at checkout.',
            'sender': 'deals@superstore.com',
            'sender_name': 'Superstore Deals',
            'sender_domain': 'superstore.com',
            'id': 'demo_4',
            'date': 'May 26, 2026 18:22',
            'is_unread': False,
            'is_starred': False
        },
        {
            'subject': 'Project Status Update & Sync Meeting',
            'body': 'Hi team, let\'s sync tomorrow morning at 10 AM EST to discuss the project milestones, deliverables, and address blockers. Please review the shared slides beforehand.',
            'sender': 'manager@company.com',
            'sender_name': 'Sarah Manager',
            'sender_domain': 'company.com',
            'id': 'demo_5',
            'date': 'May 28, 2026 17:05',
            'is_unread': True,
            'is_starred': False
        }
    ]

    results = []

    for email in samples:

        ml_clf = get_ml_classifier()
        genai_clf = get_genai_classifier()
        ensemble_clf = get_ensemble_classifier()

        ml_result = ml_clf.predict(email)
        genai_result = genai_clf.predict(email)

        ensemble = ensemble_clf.combine(
            ml_result,
            genai_result
        )

        email['classification'] = {
            'ml': ml_result,
            'genai': genai_result,
            'ensemble': ensemble
        }

        email['final_label'] = ensemble['label']
        email['final_confidence'] = ensemble['confidence']

        results.append(email)

    return jsonify({
        'emails': results,
        'total': len(results),
        'important_count': sum(1 for e in results if e['final_label'] == 'Important'),
        'normal_count': sum(1 for e in results if e['final_label'] == 'Normal')
    })


@app.route('/api/classify', methods=['POST'])
def classify_email_route():
    try:
        data = request.get_json() or {}
        subject = data.get('subject', '')
        body = data.get('body', '')
        sender = data.get('sender', '')

        # Simple domain extraction
        sender_domain = ''
        if '@' in sender:
            sender_domain = sender.split('@')[-1].strip()

        email_data = {
            'subject': subject,
            'body': body,
            'sender': sender,
            'sender_domain': sender_domain
        }

        ml_clf = get_ml_classifier()
        genai_clf = get_genai_classifier()
        ensemble_clf = get_ensemble_classifier()

        result = ensemble_clf.classify_email(email_data, ml_clf, genai_clf)
        return jsonify(result)

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            'error': str(e)
        }), 500


@app.route('/api/feedback', methods=['POST'])
def feedback_route():
    try:
        data = request.get_json() or {}
        subject = data.get('subject', '')
        body = data.get('body', '')
        correct_label = data.get('correct_label', '')

        if not correct_label or correct_label not in ('Important', 'Normal'):
            return jsonify({
                'error': 'Invalid label'
            }), 400

        feedback_list = [{
            'subject': subject,
            'body': body,
            'label': correct_label
        }]

        ml_clf = get_ml_classifier()
        ml_clf.retrain_with_feedback(feedback_list)

        return jsonify({
            'success': True
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            'error': str(e)
        }), 500


# =========================================================
# STATS
# =========================================================

@app.route('/api/stats')
def get_stats():

    try:
        ml_clf = get_ml_classifier()
        genai_clf = get_genai_classifier()

        return jsonify({
            'ml_classifier': ml_clf.get_stats(),
            'genai_classifier': genai_clf.get_status(),
            'system': {
                'credentials_file_exists':
                    Path('credentials.json').exists()
            }
        })

    except Exception as e:
        return jsonify({
            'error': str(e)
        }), 500


# =========================================================
# MAIN
# =========================================================

if __name__ == '__main__':

    print("=" * 60)
    print("Email Priority Classifier")
    print("=" * 60)
    print("Dashboard: http://localhost:5000")
    print("=" * 60)

    app.run(
        debug=True,
        host='0.0.0.0',
        port=5000
    )