"""Generate token.json for Google Calendar and Drive. Run once on your own computer.

1. In Google Cloud Console, enable the Google Calendar API and the Google Drive API.
2. Create an OAuth client ID of type "Desktop app" and download it as credentials.json
   into the project root.
3. Run:  python -m scripts.google_auth
4. Sign in with the Google account whose calendar should be used.
5. Copy the contents of token.json into the GOOGLE_TOKEN_JSON variable on your host.

Never commit credentials.json or token.json.
"""

from __future__ import annotations

from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

from app.google_services import SCOPES

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    flow = InstalledAppFlow.from_client_secrets_file(str(ROOT / "credentials.json"), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_path = ROOT / "token.json"
    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"Saved {token_path}. Keep this file private.")


if __name__ == "__main__":
    main()
