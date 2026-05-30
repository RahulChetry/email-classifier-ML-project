"""
Gmail Email Fetcher
Fetches and parses emails from Gmail API v1.
"""

import base64
import email
import re
import html
from datetime import datetime
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from backend.gmail_auth import load_credentials


def get_gmail_service():
    """Build and return an authenticated Gmail API service."""
    creds = load_credentials()
    if not creds:
        raise ValueError("Not authenticated. Please connect Gmail first.")
    return build('gmail', 'v1', credentials=creds)


def get_user_email():
    """Get the authenticated user's email address."""
    try:
        service = get_gmail_service()
        profile = service.users().getProfile(userId='me').execute()
        return profile.get('emailAddress', 'Unknown')
    except Exception:
        return 'Unknown'


def decode_body(part):
    """Decode a MIME message body part from base64."""
    data = part.get('body', {}).get('data', '')
    if data:
        try:
            return base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
        except Exception:
            return ''
    return ''


def strip_html(html_content):
    """Strip HTML tags and decode entities."""
    if not html_content:
        return ''
    # Remove style/script blocks
    html_content = re.sub(r'<(style|script)[^>]*>.*?</\1>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
    # Remove HTML tags
    clean = re.sub(r'<[^>]+>', ' ', html_content)
    # Decode HTML entities
    clean = html.unescape(clean)
    # Collapse whitespace
    clean = re.sub(r'\s+', ' ', clean).strip()
    return clean


def extract_body(payload):
    """Recursively extract plain text body from email payload."""
    mime_type = payload.get('mimeType', '')
    parts = payload.get('parts', [])

    if mime_type == 'text/plain':
        return decode_body(payload)

    if mime_type == 'text/html':
        return strip_html(decode_body(payload))

    # Multipart: prefer plain text
    plain_text = ''
    html_text = ''

    for part in parts:
        part_mime = part.get('mimeType', '')
        sub_parts = part.get('parts', [])

        if part_mime == 'text/plain':
            plain_text += decode_body(part)
        elif part_mime == 'text/html':
            html_text += strip_html(decode_body(part))
        elif sub_parts:
            # Nested multipart
            result = extract_body(part)
            if result:
                plain_text += result

    return plain_text.strip() or html_text.strip()


def parse_email(msg_data):
    """Parse a raw Gmail message into a structured dict."""
    payload = msg_data.get('payload', {})
    headers = {h['name'].lower(): h['value'] for h in payload.get('headers', [])}

    # Extract fields
    subject = headers.get('subject', '(No Subject)')
    sender = headers.get('from', 'Unknown')
    to = headers.get('to', '')
    date_str = headers.get('date', '')
    message_id = msg_data.get('id', '')
    thread_id = msg_data.get('threadId', '')
    snippet = msg_data.get('snippet', '')
    labels = msg_data.get('labelIds', [])

    # Parse date
    try:
        # Gmail internal date is in milliseconds
        internal_date = int(msg_data.get('internalDate', 0)) / 1000
        date_obj = datetime.fromtimestamp(internal_date)
        date_formatted = date_obj.strftime('%b %d, %Y %H:%M')
        date_iso = date_obj.isoformat()
    except Exception:
        date_formatted = date_str
        date_iso = date_str

    # Extract body
    body = extract_body(payload)
    body_preview = body[:500] if body else snippet

    # Extract sender name and email separately
    sender_match = re.match(r'^(.+?)\s*<(.+?)>$', sender)
    if sender_match:
        sender_name = sender_match.group(1).strip().strip('"')
        sender_email = sender_match.group(2).strip()
    else:
        sender_name = sender
        sender_email = sender

    # Get sender domain
    domain_match = re.search(r'@([\w.-]+)', sender_email)
    sender_domain = domain_match.group(1) if domain_match else ''

    # Gmail native importance label
    is_gmail_important = 'IMPORTANT' in labels
    is_starred = 'STARRED' in labels
    is_unread = 'UNREAD' in labels

    return {
        'id': message_id,
        'thread_id': thread_id,
        'subject': subject,
        'sender': sender,
        'sender_name': sender_name,
        'sender_email': sender_email,
        'sender_domain': sender_domain,
        'to': to,
        'date': date_formatted,
        'date_iso': date_iso,
        'snippet': snippet,
        'body': body,
        'body_preview': body_preview,
        'labels': labels,
        'is_gmail_important': is_gmail_important,
        'is_starred': is_starred,
        'is_unread': is_unread,
    }


def fetch_emails(max_results=50, label_ids=None, query=''):
    """
    Fetch emails from Gmail inbox.

    Args:
        max_results: Maximum number of emails to fetch (default 50)
        label_ids: List of label IDs to filter (default: INBOX)
        query: Gmail search query string

    Returns:
        List of parsed email dicts
    """
    try:
        service = get_gmail_service()

        if label_ids is None:
            label_ids = ['INBOX']

        # List messages
        list_kwargs = {
            'userId': 'me',
            'maxResults': max_results,
            'labelIds': label_ids,
        }
        if query:
            list_kwargs['q'] = query

        result = service.users().messages().list(**list_kwargs).execute()
        messages = result.get('messages', [])

        if not messages:
            return []

        from concurrent.futures import ThreadPoolExecutor

        def fetch_and_parse(msg_id):
            try:
                msg_data = service.users().messages().get(
                    userId='me',
                    id=msg_id,
                    format='full'
                ).execute()
                return parse_email(msg_data)
            except Exception as e:
                print(f"Error fetching message {msg_id}: {e}")
                return None

        emails = []
        msg_ids = [msg['id'] for msg in messages]

        # Fetch up to 15 emails in parallel
        with ThreadPoolExecutor(max_workers=15) as executor:
            results = executor.map(fetch_and_parse, msg_ids)

        for res in results:
            if res:
                emails.append(res)

        return emails

    except HttpError as e:
        print(f"Gmail API error: {e}")
        raise


def fetch_email_by_id(email_id):
    """Fetch a single email by its ID."""
    try:
        service = get_gmail_service()
        msg_data = service.users().messages().get(
            userId='me',
            id=email_id,
            format='full'
        ).execute()
        return parse_email(msg_data)
    except HttpError as e:
        print(f"Error fetching email {email_id}: {e}")
        raise


def get_labels():
    """Get all Gmail labels for the user."""
    try:
        service = get_gmail_service()
        result = service.users().labels().list(userId='me').execute()
        return result.get('labels', [])
    except HttpError as e:
        print(f"Error fetching labels: {e}")
        return []
