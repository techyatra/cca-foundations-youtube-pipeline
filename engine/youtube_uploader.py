"""Resumable YouTube Data API v3 uploads (OAuth installed app credentials)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

Scopes: tuple[str, ...] = ("https://www.googleapis.com/auth/youtube.upload",)


def upload_video_resumable(
    *,
    client_secret_json: Path,
    video_path: Path,
    title: str,
    description: str,
    tags: Iterable[str] | None,
    category_id: str = "27",
    privacy_status: str = "private",
    token_cache: Path | None = None,
    dry_run: bool = False,
) -> str | None:
    if dry_run:
        print(f"[dry-run] would upload `{video_path}` titled `{title[:120]}`")
        return None
    secret = Path(client_secret_json)
    if not secret.is_file():
        raise FileNotFoundError(f"OAuth client secrets missing -> `{secret}`.")

    tok = Path(token_cache or (secret.parent / "youtube_token.json"))

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    scopes = list(Scopes)
    credentials: Credentials | None = None
    if tok.is_file():
        credentials = Credentials.from_authorized_user_file(str(tok), scopes)
    if not credentials:
        flow = InstalledAppFlow.from_client_secrets_file(str(secret), scopes=scopes)
        credentials = flow.run_local_server(port=8080)

    assert credentials is not None
    if getattr(credentials, "expired", False) and credentials.refresh_token:
        credentials.refresh(Request())

    yt = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    meta: dict[str, Any] = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": list(tags or ()),
            "categoryId": str(category_id),
        },
        "status": {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": False},
    }
    rsp = yt.videos().insert(
        part="snippet,status",
        body=meta,
        media_body=MediaFileUpload(str(video_path)),
    ).execute()
    vid = rsp.get("id")
    return str(vid) if vid else None
