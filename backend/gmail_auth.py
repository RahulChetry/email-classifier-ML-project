import pickle
from pathlib import Path

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
]

BASE_DIR = Path(__file__).parent.parent

TOKEN_PATH = BASE_DIR / "token.pickle"
CREDENTIALS_PATH = BASE_DIR / "credentials.json"

REDIRECT_URI = "http://localhost:5000/auth/callback"


def get_oauth_flow():

    flow = Flow.from_client_secrets_file(
        str(CREDENTIALS_PATH),
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI
    )

    return flow


def get_authorization_url():

    flow = get_oauth_flow()

    auth_url, _ = flow.authorization_url(
        access_type='offline',
        prompt='consent',
        include_granted_scopes='true'
    )

    return auth_url, flow.code_verifier


def exchange_code_for_token(code, code_verifier=None):

    if code_verifier:
        flow = Flow.from_client_secrets_file(
            str(CREDENTIALS_PATH),
            scopes=SCOPES,
            redirect_uri=REDIRECT_URI,
            code_verifier=code_verifier
        )
    else:
        flow = get_oauth_flow()

    flow.fetch_token(code=code)

    creds = flow.credentials

    with open(TOKEN_PATH, 'wb') as token:
        pickle.dump(creds, token)

    return creds


def load_credentials():

    if not TOKEN_PATH.exists():
        return None

    try:
        with open(TOKEN_PATH, 'rb') as token:
            creds = pickle.load(token)

        if creds.expired and creds.refresh_token:
            creds.refresh(Request())

            with open(TOKEN_PATH, 'wb') as token_file:
                pickle.dump(creds, token_file)

        return creds

    except Exception:
        return None


def is_authenticated():

    creds = load_credentials()

    return creds is not None and creds.valid


def revoke_credentials():

    if TOKEN_PATH.exists():
        TOKEN_PATH.unlink()