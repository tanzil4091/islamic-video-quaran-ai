"""Connect your Facebook Page in one step.

    python fb_connect.py

Before running, get a *User* token from the Graph API Explorer (see the steps it
prints). This script then:
  1. turns it into a long-lived token using your App ID + App Secret,
  2. lists the Pages you manage and lets you pick one,
  3. saves a Page token that does not expire to .env (FB_PAGE_ID, FB_PAGE_TOKEN),
  4. checks the permissions needed for posting Reels.

Tokens are typed in hidden and only written to .env (which git ignores).
"""

from __future__ import annotations

import getpass
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

from topic_research import load_env

ROOT = Path(__file__).parent
ENV = ROOT / ".env"
GRAPH = "https://graph.facebook.com"
NEEDED = {"pages_show_list", "pages_read_engagement", "pages_manage_posts"}

STEPS = """
Before you continue (one time, about 3 minutes):

 1. Open https://developers.facebook.com/apps and click your app
    (or Create App > use case "Manage everything on your Page").
 2. App settings > Basic: copy the App ID and App Secret (you'll paste them below).
 3. Open https://developers.facebook.com/tools/explorer
    - "Meta App": choose your app
    - "User or Page": choose "User Token"
    - Permissions: add  pages_show_list, pages_read_engagement, pages_manage_posts
    - Click "Generate Access Token"
    - IMPORTANT: in the Facebook pop-up, click "Edit access" / "Opt in to all
      current and future Pages" and make sure YOUR PAGE IS TICKED. If no Page is
      ticked, the app cannot see it (this is the usual reason it "won't connect").
    - Copy the long token shown in the Explorer.
"""


def set_env(values: dict[str, str]) -> None:
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    done = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in values and not line.lstrip().startswith("#"):
            lines[i] = f"{key}={values[key]}"
            done.add(key)
    lines += [f"{k}={v}" for k, v in values.items() if k not in done]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(ENV, 0o600)


def graph(path: str, version: str, **params) -> dict:
    r = requests.get(f"{GRAPH}/{version}/{path.lstrip('/')}", params=params, timeout=30)
    data = r.json()
    if "error" in data:
        err = data["error"]
        sys.exit(f"\nFacebook said: {err.get('message')} (code {err.get('code')})")
    return data


def ask(prompt: str, current: str = "", secret: bool = False) -> str:
    if current:
        return current
    value = (getpass.getpass if secret else input)(prompt).strip()
    if not value:
        sys.exit("Nothing entered, stopping.")
    return value


def main() -> int:
    load_env()
    version = os.environ.get("FB_GRAPH_VERSION", "v23.0")
    print(STEPS)
    app_id = ask("App ID: ", os.environ.get("FB_APP_ID", ""))
    app_secret = ask("App Secret (hidden): ", os.environ.get("FB_APP_SECRET", ""), secret=True)
    user_token = ask("User token from the Explorer (hidden): ", os.environ.get("FB_USER_TOKEN", ""),
                     secret=True)
    set_env({"FB_APP_ID": app_id, "FB_APP_SECRET": app_secret})

    print("\n1/3 Getting a long-lived token...")
    long_user = graph("oauth/access_token", version, grant_type="fb_exchange_token",
                      client_id=app_id, client_secret=app_secret,
                      fb_exchange_token=user_token)["access_token"]

    perms = graph("me/permissions", version, access_token=long_user).get("data", [])
    granted = {p["permission"] for p in perms if p.get("status") == "granted"}
    missing = NEEDED - granted
    if missing:
        sys.exit(f"\nThe token is missing: {', '.join(sorted(missing))}.\n"
                 "Add them in the Explorer, click Generate Access Token again, then re-run.")

    print("2/3 Finding your Pages...")
    pages = graph("me/accounts", version, access_token=long_user,
                  fields="id,name,access_token,tasks").get("data", [])
    if not pages:
        sys.exit("\nNo Pages found for this token. In the Explorer pop-up, click 'Edit access'\n"
                 "and tick your Page, generate the token again, then re-run.\n"
                 "Also check you are an admin of the Page (Page > Settings > Page access,\n"
                 "'Facebook access' with full control).")
    for i, p in enumerate(pages, 1):
        print(f"   {i}. {p['name']}  (id {p['id']})")
    wanted = os.environ.get("FB_PAGE_NAME", "").strip().lower()
    if len(pages) == 1:
        page = pages[0]
    elif wanted:
        match = [p for p in pages if p["name"].lower() == wanted]
        if not match:
            sys.exit(f"No Page named {wanted!r}. Set FB_PAGE_NAME in .env to one of the names above.")
        page = match[0]
    elif sys.stdin.isatty():
        page = pages[int(ask(f"Which Page? 1-{len(pages)}: ")) - 1]
    else:
        sys.exit("You manage several Pages. Put FB_PAGE_NAME=<exact name> in .env and run again.")
    if "CREATE_CONTENT" not in page.get("tasks", []):
        print("   Warning: your role on this Page may not allow posting (needs full control).")

    print("3/3 Checking the Page token...")
    info = graph("debug_token", version, input_token=page["access_token"],
                 access_token=f"{app_id}|{app_secret}")["data"]
    expires = info.get("expires_at", 0)
    when = "never expires" if not expires else \
        "expires " + datetime.fromtimestamp(expires, timezone.utc).strftime("%Y-%m-%d")
    # the short-lived user token is no longer needed: clear it from .env
    set_env({"FB_PAGE_ID": page["id"], "FB_PAGE_TOKEN": page["access_token"], "FB_USER_TOKEN": ""})
    print(f"\nConnected: {page['name']} (id {page['id']}). Token {when}.")
    print("Saved FB_PAGE_ID and FB_PAGE_TOKEN to .env. You're ready to post.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
