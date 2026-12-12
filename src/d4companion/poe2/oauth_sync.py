from __future__ import annotations

"""Official Path of Exile 2 OAuth 2.1 PKCE Client, Batch Bag Scanner & PoB2 Character Sync.

100% GGG ToS-compliant, strictly user-initiated (zero background polling, zero automation):
1. Official GGG OAuth 2.1 Public Client (PKCE S256) with loopback redirect
   (`http://127.0.0.1:18444/poe2/oauth/callback`):
   - `GET https://api.pathofexile.com/character/poe2`
   - `GET https://api.pathofexile.com/character/poe2/{name}`
   - Syncs ALL equipped gear into `Poe2GearLedger` AND batch-evaluates every gear/Waystone
     item sitting inside the player's `MainInventory` (bag) in one click — zero manual Ctrl+C!
2. Zero-Approval PoB2 Character Equipment & Survival Stats Sync:
   - Works immediately today without waiting for GGG OAuth approval.
   - Imports worn gear from any PoB2 share code / `pobb.in` link / XML directly into
     `Poe2GearLedger` and populates Resistances, Spirit & Attributes in `ProgressStore`.
"""

import base64
import hashlib
import html
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from d4companion.paths import get_runtime_root
from d4companion.poe2.clipboard_parser import _ITEM_CLASS_TO_SLOT, _classify_mod_line, parse_poe2_clipboard
from d4companion.poe2.evaluator import Poe2EvaluationResult, evaluate_poe2_item
from d4companion.poe2.gear_ledger import Poe2GearLedger
from d4companion.poe2.importers import decode_pob2_code
from d4companion.poe2.models import Poe2Item, Poe2Mod
from d4companion.poe2.schema import Poe2BuildProfile

GGG_OAUTH_AUTHORIZE_URL = "https://www.pathofexile.com/oauth/authorize"
GGG_OAUTH_TOKEN_URL = "https://www.pathofexile.com/oauth/token"
GGG_API_BASE_URL = "https://api.pathofexile.com"
DEFAULT_POE2_OAUTH_SCOPES = "account:profile account:characters"
DEFAULT_POE2_OAUTH_CONTACT = "https://github.com/beyazitisk/diablo4-poe2-companion"
POE2_OAUTH_CALLBACK_PATH = "/poe2/oauth/callback"

# Signature for pluggable HTTP transport (used in offline tests):
# (method, url, headers, body_bytes_or_None) -> (status_code, response_bytes)
HttpTransport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]

_FRAME_TYPE_TO_RARITY: dict[int, str] = {
    0: "normal",
    1: "magic",
    2: "rare",
    3: "unique",
    4: "gem",
    5: "currency",
    6: "unknown",
    7: "quest",
    9: "unique",
}

_GGG_EQUIP_INVENTORY_IDS: dict[str, tuple[str, str | None]] = {
    "weapon": ("weapon", None),
    "weapon2": ("weapon", None),
    "offhand": ("offhand", None),
    "offhand2": ("offhand", None),
    "helm": ("helmet", None),
    "helmet": ("helmet", None),
    "bodyarmour": ("body_armour", None),
    "gloves": ("gloves", None),
    "boots": ("boots", None),
    "belt": ("belt", None),
    "amulet": ("amulet", None),
    "ring": ("ring", "ring_1"),
    "ring2": ("ring", "ring_2"),
}

_SKIP_INVENTORY_IDS: frozenset[str] = frozenset(
    {"flask", "flasks", "charm", "charms", "passivejewels", "atlaspassivejewels", "cursor"}
)

_BAG_INVENTORY_IDS: frozenset[str] = frozenset({"maininventory", "backpack", "inventory"})

_POB2_SLOT_MAP: dict[str, tuple[str, str | None]] = {
    "weapon 1": ("weapon", None),
    "weapon 1 swap": ("weapon", None),
    "weapon 2": ("offhand", None),
    "weapon 2 swap": ("offhand", None),
    "helmet": ("helmet", None),
    "body armour": ("body_armour", None),
    "gloves": ("gloves", None),
    "boots": ("boots", None),
    "belt": ("belt", None),
    "amulet": ("amulet", None),
    "ring 1": ("ring", "ring_1"),
    "ring 2": ("ring", "ring_2"),
}

_BASE_SLOT_HINTS: tuple[tuple[str, str, str], ...] = (
    ("waystone", "Waystones", "waystone"),
    ("quiver", "Quivers", "quiver"),
    ("buckler", "Bucklers", "shield"),
    ("shield", "Shields", "shield"),
    ("targe", "Shields", "shield"),
    ("focus", "Foci", "focus"),
    ("sceptre", "Sceptres", "sceptre"),
    ("crossbow", "Crossbows", "weapon"),
    ("quarterstaff", "Quarterstaves", "weapon"),
    ("bow", "Bows", "weapon"),
    ("wand", "Wands", "weapon"),
    ("staff", "Staves", "weapon"),
    ("mace", "Two Hand Maces", "weapon"),
    ("hammer", "Two Hand Maces", "weapon"),
    ("maul", "Two Hand Maces", "weapon"),
    ("spear", "Spears", "weapon"),
    ("talisman", "Talismans", "weapon"),
    ("flail", "Flails", "weapon"),
    ("dagger", "Daggers", "weapon"),
    ("sword", "One Hand Swords", "weapon"),
    ("axe", "One Hand Axes", "weapon"),
    ("claw", "Claws", "weapon"),
    ("amulet", "Amulets", "amulet"),
    ("ring", "Rings", "ring"),
    ("belt", "Belts", "belt"),
    ("sash", "Belts", "belt"),
    ("helm", "Helmets", "helmet"),
    ("hood", "Helmets", "helmet"),
    ("circlet", "Helmets", "helmet"),
    ("crown", "Helmets", "helmet"),
    ("mask", "Helmets", "helmet"),
    ("cap", "Helmets", "helmet"),
    ("tiara", "Helmets", "helmet"),
    ("glove", "Gloves", "gloves"),
    ("gauntlet", "Gloves", "gloves"),
    ("mitt", "Gloves", "gloves"),
    ("bracer", "Gloves", "gloves"),
    ("wrap", "Gloves", "gloves"),
    ("boot", "Boots", "boots"),
    ("greave", "Boots", "boots"),
    ("slipper", "Boots", "boots"),
    ("sandal", "Boots", "boots"),
    ("shoe", "Boots", "boots"),
    ("sabaton", "Boots", "boots"),
    ("cuirass", "Body Armours", "body_armour"),
    ("armour", "Body Armours", "body_armour"),
    ("plate", "Body Armours", "body_armour"),
    ("robe", "Body Armours", "body_armour"),
    ("garb", "Body Armours", "body_armour"),
    ("vest", "Body Armours", "body_armour"),
    ("coat", "Body Armours", "body_armour"),
    ("tunic", "Body Armours", "body_armour"),
    ("jacket", "Body Armours", "body_armour"),
    ("raiment", "Body Armours", "body_armour"),
    ("mantle", "Body Armours", "body_armour"),
    ("mail", "Body Armours", "body_armour"),
    ("brigandine", "Body Armours", "body_armour"),
    ("doublet", "Body Armours", "body_armour"),
    ("jewel", "Jewels", "jewel"),
    ("flask", "Life Flasks", "flask"),
    ("charm", "Charms", "charm"),
)

_VERDICT_SORT_ORDER: dict[str, int] = {
    "KEEP": 0,
    "TRADE": 1,
    "CRAFT": 2,
    "SALVAGE_BENCH": 3,
    "DISENCHANT": 4,
    "VENDOR": 5,
}


def _clean_ggg_markup(raw: str) -> str:
    return re.sub(r"<<[^>]+>>", "", raw or "").strip()


def default_poe2_oauth_redirect_uri(port: int = 18444) -> str:
    return f"http://127.0.0.1:{int(port)}{POE2_OAUTH_CALLBACK_PATH}"


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_poe2_oauth_authorize_url(
    client_id: str,
    *,
    redirect_uri: str,
    code_challenge: str,
    state: str,
    scopes: str = DEFAULT_POE2_OAUTH_SCOPES,
) -> str:
    params = {
        "client_id": client_id.strip(),
        "response_type": "code",
        "scope": scopes.strip() or DEFAULT_POE2_OAUTH_SCOPES,
        "state": state,
        "redirect_uri": redirect_uri,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{GGG_OAUTH_AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


@dataclass
class Poe2OAuthTokens:
    access_token: str = ""
    refresh_token: str = ""
    token_type: str = "Bearer"
    expires_at: float = 0.0
    scope: str = DEFAULT_POE2_OAUTH_SCOPES
    account_name: str = ""
    client_id: str = ""

    @property
    def is_connected(self) -> bool:
        return bool(self.access_token or self.refresh_token)

    @property
    def is_expired(self) -> bool:
        if not self.access_token:
            return True
        if self.expires_at <= 0:
            return False
        return time.time() >= (self.expires_at - 60.0)


@dataclass(frozen=True)
class Poe2CharacterInfo:
    name: str
    class_name: str = ""
    league: str = ""
    level: int = 1
    realm: str = "poe2"
    current: bool = False


@dataclass
class Poe2BagScanRow:
    item: Poe2Item
    evaluation: Poe2EvaluationResult
    x: int | None = None
    y: int | None = None
    is_upgrade: bool = False
    is_deadly_waystone: bool = False


@dataclass
class Poe2CharacterSyncSummary:
    success: bool
    source: str  # "ggg_oauth" | "pob2"
    character_name: str = ""
    class_name: str = ""
    ascendancy: str = ""
    league: str = ""
    level: int = 0
    equipped_synced: int = 0
    bag_scanned: int = 0
    bag_rows: list[Poe2BagScanRow] = field(default_factory=list)
    survival_stats: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


class Poe2OAuthTokenStore:
    """Stores GGG OAuth tokens locally inside `%LOCALAPPDATA%\\SanctumForge\\poe2_oauth_tokens.json`."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else (get_runtime_root() / "poe2_oauth_tokens.json")

    def load(self) -> Poe2OAuthTokens:
        if not self.path.exists():
            return Poe2OAuthTokens()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return Poe2OAuthTokens()
            return Poe2OAuthTokens(
                access_token=str(raw.get("access_token") or ""),
                refresh_token=str(raw.get("refresh_token") or ""),
                token_type=str(raw.get("token_type") or "Bearer"),
                expires_at=float(raw.get("expires_at") or 0.0),
                scope=str(raw.get("scope") or DEFAULT_POE2_OAUTH_SCOPES),
                account_name=str(raw.get("account_name") or ""),
                client_id=str(raw.get("client_id") or ""),
            )
        except Exception:
            return Poe2OAuthTokens()

    def save(self, tokens: Poe2OAuthTokens) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(tokens), indent=2, ensure_ascii=False), encoding="utf-8")

    def clear(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except Exception:
            pass


def _default_http_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return int(getattr(resp, "status", 200)), resp.read()
    except urllib.error.HTTPError as exc:
        err_body = exc.read() if exc.fp is not None else b""
        return int(exc.code), err_body


class Poe2OAuthClient:
    """Official GGG OAuth 2.1 Public Client (PKCE S256) for Path of Exile 2 character & inventory sync."""

    def __init__(
        self,
        client_id: str,
        *,
        redirect_uri: str | None = None,
        port: int = 18444,
        token_store: Poe2OAuthTokenStore | None = None,
        contact: str = DEFAULT_POE2_OAUTH_CONTACT,
        version: str = "1.2.0",
        http_fn: HttpTransport | None = None,
    ) -> None:
        self.client_id = client_id.strip()
        self.redirect_uri = redirect_uri or default_poe2_oauth_redirect_uri(port)
        self.port = int(port)
        self.token_store = token_store or Poe2OAuthTokenStore()
        self.contact = contact
        self.version = version
        self._http: HttpTransport = http_fn or _default_http_transport
        self._pending_state: str = ""
        self._pending_verifier: str = ""

    @property
    def user_agent(self) -> str:
        cid = self.client_id or "sanctumforge"
        return f"OAuth {cid}/{self.version} (contact: {self.contact})"

    def prepare_authorization(self, scopes: str = DEFAULT_POE2_OAUTH_SCOPES) -> tuple[str, str, str]:
        """Generate fresh PKCE challenge + CSRF state and return `(auth_url, state, code_verifier)`."""
        if not self.client_id:
            raise ValueError("GGG OAuth Client ID is required before connecting.")
        verifier, challenge = generate_pkce_pair()
        state = secrets.token_urlsafe(24)
        self._pending_state = state
        self._pending_verifier = verifier
        url = build_poe2_oauth_authorize_url(
            self.client_id,
            redirect_uri=self.redirect_uri,
            code_challenge=challenge,
            state=state,
            scopes=scopes,
        )
        return url, state, verifier

    def handle_callback_query(self, params: dict[str, str]) -> tuple[bool, str, Poe2OAuthTokens | None]:
        """Validate loopback callback query params and exchange the authorization code for tokens."""
        err = (params.get("error") or "").strip()
        if err:
            desc = (params.get("error_description") or err).strip()
            return False, f"GGG OAuth error: {desc}", None
        code = (params.get("code") or "").strip()
        state = (params.get("state") or "").strip()
        if not code:
            return False, "Missing authorization code in callback.", None
        if not self._pending_state or state != self._pending_state:
            return False, "OAuth state mismatch (please restart sign-in).", None
        verifier = self._pending_verifier
        self._pending_state = ""
        self._pending_verifier = ""
        try:
            tokens = self.exchange_code(code, verifier)
            return True, f"Connected as {tokens.account_name or 'PoE 2 Account'}!", tokens
        except Exception as exc:
            return False, str(exc), None

    def exchange_code(self, code: str, code_verifier: str) -> Poe2OAuthTokens:
        form = urllib.parse.urlencode(
            {
                "client_id": self.client_id,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
                "scope": DEFAULT_POE2_OAUTH_SCOPES,
                "code_verifier": code_verifier,
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        status, raw = self._http("POST", GGG_OAUTH_TOKEN_URL, headers, form)
        if status < 200 or status >= 300:
            raise RuntimeError(f"GGG OAuth token exchange failed (HTTP {status}): {raw.decode('utf-8', errors='replace')[:240]}")
        data = json.loads(raw.decode("utf-8", errors="replace"))
        expires_in = float(data.get("expires_in") or 36000)
        tokens = Poe2OAuthTokens(
            access_token=str(data.get("access_token") or ""),
            refresh_token=str(data.get("refresh_token") or ""),
            token_type=str(data.get("token_type") or "Bearer"),
            expires_at=time.time() + expires_in,
            scope=str(data.get("scope") or DEFAULT_POE2_OAUTH_SCOPES),
            account_name=str(data.get("username") or ""),
            client_id=self.client_id,
        )
        if not tokens.account_name and tokens.access_token:
            try:
                prof = self._api_get_json("/profile", tokens)
                if isinstance(prof, dict) and prof.get("name"):
                    tokens.account_name = str(prof["name"])
            except Exception:
                pass
        self.token_store.save(tokens)
        return tokens

    def refresh_tokens(self, tokens: Poe2OAuthTokens | None = None) -> Poe2OAuthTokens:
        cur = tokens or self.token_store.load()
        if not cur.refresh_token:
            raise RuntimeError("No GGG OAuth refresh token saved; please reconnect your account.")
        cid = self.client_id or cur.client_id
        form = urllib.parse.urlencode(
            {
                "client_id": cid,
                "grant_type": "refresh_token",
                "refresh_token": cur.refresh_token,
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        status, raw = self._http("POST", GGG_OAUTH_TOKEN_URL, headers, form)
        if status < 200 or status >= 300:
            raise RuntimeError(f"GGG OAuth token refresh failed (HTTP {status}). Please reconnect.")
        data = json.loads(raw.decode("utf-8", errors="replace"))
        expires_in = float(data.get("expires_in") or 36000)
        updated = Poe2OAuthTokens(
            access_token=str(data.get("access_token") or ""),
            refresh_token=str(data.get("refresh_token") or cur.refresh_token),
            token_type=str(data.get("token_type") or "Bearer"),
            expires_at=time.time() + expires_in,
            scope=str(data.get("scope") or cur.scope),
            account_name=str(data.get("username") or cur.account_name),
            client_id=cid,
        )
        self.token_store.save(updated)
        return updated

    def get_valid_tokens(self) -> Poe2OAuthTokens:
        tokens = self.token_store.load()
        if not tokens.is_connected:
            raise RuntimeError("GGG account not connected yet.")
        if tokens.is_expired and tokens.refresh_token:
            return self.refresh_tokens(tokens)
        return tokens

    def _api_get_json(self, path: str, tokens: Poe2OAuthTokens | None = None) -> Any:
        tok = tokens or self.get_valid_tokens()
        url = f"{GGG_API_BASE_URL}{path}"
        headers = {
            "Authorization": f"Bearer {tok.access_token}",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        status, raw = self._http("GET", url, headers, None)
        if status == 401 and tok.refresh_token and tokens is None:
            tok = self.refresh_tokens(tok)
            headers["Authorization"] = f"Bearer {tok.access_token}"
            status, raw = self._http("GET", url, headers, None)
        if status == 429:
            raise RuntimeError("GGG API rate limit reached (HTTP 429). Wait a few seconds and try again.")
        if status < 200 or status >= 300:
            raise RuntimeError(f"GGG API error (HTTP {status}): {raw.decode('utf-8', errors='replace')[:220]}")
        return json.loads(raw.decode("utf-8", errors="replace"))

    def list_characters(self) -> list[Poe2CharacterInfo]:
        payload = self._api_get_json("/character/poe2")
        raw_list = payload.get("characters", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
        out: list[Poe2CharacterInfo] = []
        for entry in raw_list:
            if not isinstance(entry, dict):
                continue
            cname = str(entry.get("name") or "").strip()
            if not cname:
                continue
            out.append(
                Poe2CharacterInfo(
                    name=cname,
                    class_name=str(entry.get("class") or ""),
                    league=str(entry.get("league") or ""),
                    level=int(entry.get("level") or 1),
                    realm=str(entry.get("realm") or "poe2"),
                    current=bool(entry.get("current", False)),
                )
            )
        return out

    def fetch_character_detail(self, character_name: str) -> dict[str, Any]:
        quoted = urllib.parse.quote(character_name.strip(), safe="")
        data = self._api_get_json(f"/character/poe2/{quoted}")
        if not isinstance(data, dict):
            raise RuntimeError("Unexpected GGG character response format.")
        return data

    def start_one_shot_callback_server(
        self,
        on_done: Callable[[bool, str, Poe2OAuthTokens | None], None],
        *,
        timeout_seconds: float = 180.0,
    ) -> tuple[bool, str]:
        """Fallback loopback HTTP server on `127.0.0.1:<port>` if LocalImportBridge is disabled."""
        client_ref = self
        done_event = threading.Event()

        class _CbHandler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path.rstrip("/") != POE2_OAUTH_CALLBACK_PATH:
                    self.send_response(404)
                    self.end_headers()
                    return
                q = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items() if v}
                ok, msg, toks = client_ref.handle_callback_query(q)
                body = render_oauth_callback_html(ok, msg).encode("utf-8")
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                done_event.set()
                try:
                    on_done(ok, msg, toks)
                except Exception:
                    pass

        try:
            srv = ThreadingHTTPServer(("127.0.0.1", self.port), _CbHandler)
            srv.timeout = 1.0
        except Exception as exc:
            return False, f"Could not bind 127.0.0.1:{self.port}: {exc}"

        def _serve_until_done() -> None:
            deadline = time.time() + timeout_seconds
            try:
                while not done_event.is_set() and time.time() < deadline:
                    srv.handle_request()
            finally:
                try:
                    srv.server_close()
                except Exception:
                    pass

        threading.Thread(target=_serve_until_done, name="poe2-oauth-cb", daemon=True).start()
        return True, f"Listening on {self.redirect_uri}"


def render_oauth_callback_html(ok: bool, message: str) -> str:
    color = "#5fe39d" if ok else "#f28b82"
    title = "SanctumForge — Path of Exile 2 Connected" if ok else "SanctumForge — OAuth Error"
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{background:#12100e;color:#f5ecde;font-family:Segoe UI,sans-serif;"
        "display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}"
        ".box{background:#1b1714;border:1px solid #3c342b;border-radius:12px;padding:28px 34px;max-width:460px;text-align:center;}"
        f"h2{{color:{color};margin:0 0 10px;}}p{{color:#cfc5b7;font-size:14px;line-height:1.5;}}</style></head>"
        f"<body><div class='box'><h2>{html.escape('✓ ' + title if ok else '⚠ ' + title)}</h2>"
        f"<p>{html.escape(message)}</p>"
        "<p style='color:#8f857a;font-size:12px;'>You can close this tab and return to SanctumForge.</p>"
        "</div></body></html>"
    )


# =============================================================================
# GGG API ITEM JSON -> Poe2Item CONVERTER
# =============================================================================
def _infer_class_and_slot_from_text(base_type: str, type_line: str, fallback_slot: str = "unknown") -> tuple[str, str]:
    blob = f"{base_type} {type_line}".lower()
    for kw, cls_name, slot in _BASE_SLOT_HINTS:
        if kw in blob:
            return cls_name, slot
    return "Unknown", fallback_slot


def _parse_damage_range(val_str: str) -> tuple[float, float] | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", val_str)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def parse_ggg_api_item(raw: dict[str, Any]) -> tuple[Poe2Item, str | None]:
    """Convert an official GGG API PoE 2 item dict into `(Poe2Item, optional_subslot)`."""
    frame_type = int(raw.get("frameType", 0) or 0)
    rarity = _FRAME_TYPE_TO_RARITY.get(frame_type, "unknown")

    name = _clean_ggg_markup(str(raw.get("name") or ""))
    base_type = _clean_ggg_markup(str(raw.get("baseType") or ""))
    type_line = _clean_ggg_markup(str(raw.get("typeLine") or ""))
    if not base_type:
        base_type = type_line
    if not name:
        name = type_line or base_type or "Unknown Item"

    inv_id = str(raw.get("inventoryId") or "").strip()
    inv_low = inv_id.lower()

    item_class = "Unknown"
    slot = "unknown"
    subslot: str | None = None

    if inv_low in _GGG_EQUIP_INVENTORY_IDS:
        mapped_slot, mapped_sub = _GGG_EQUIP_INVENTORY_IDS[inv_low]
        subslot = mapped_sub
        if mapped_slot == "offhand":
            item_class, inferred = _infer_class_and_slot_from_text(base_type, type_line, fallback_slot="shield")
            slot = inferred if inferred in ("quiver", "shield", "focus", "sceptre", "weapon") else "shield"
        else:
            slot = mapped_slot
            item_class, _ = _infer_class_and_slot_from_text(base_type, type_line, fallback_slot=slot)
    else:
        item_class, slot = _infer_class_and_slot_from_text(base_type, type_line, fallback_slot="unknown")
        if slot == "unknown":
            if rarity == "currency":
                slot = "currency"
                item_class = "Stackable Currency"
            elif rarity == "gem":
                slot = "gem"
                item_class = "Skill Gems"

    # Also honor explicit `itemClass` if GGG supplies it in future PoE 2 schemas
    explicit_cls = str(raw.get("itemClass") or "").strip()
    if explicit_cls:
        item_class = explicit_cls
        if slot == "unknown":
            slot = _ITEM_CLASS_TO_SLOT.get(explicit_cls.lower(), slot)

    ilvl_raw = raw.get("ilvl", raw.get("itemLevel"))
    ilvl = int(ilvl_raw) if ilvl_raw is not None else None

    sockets_list = raw.get("sockets") if isinstance(raw.get("sockets"), list) else []
    socketed_items = raw.get("socketedItems") if isinstance(raw.get("socketedItems"), list) else []

    item = Poe2Item(
        item_class=item_class,
        slot=slot,
        rarity=rarity,
        name=name,
        base_type=base_type,
        item_level=ilvl,
        sockets_total=len(sockets_list),
        sockets_filled=len(socketed_items),
        is_corrupted=bool(raw.get("corrupted", False)),
        is_mirrored=bool(raw.get("duplicated", False) or raw.get("mirrored", False)),
        is_unidentified=not bool(raw.get("identified", True)),
    )

    # Parse `properties` (Quality, Weapon Damage / APS, Defences, Waystone Tier)
    phys_avg = 0.0
    ele_avg = 0.0
    for prop in raw.get("properties") or []:
        if not isinstance(prop, dict):
            continue
        pname = _clean_ggg_markup(str(prop.get("name") or "")).lower()
        values = prop.get("values") if isinstance(prop.get("values"), list) else []
        first_val = str(values[0][0]) if (values and isinstance(values[0], (list, tuple)) and values[0]) else ""
        if pname == "quality":
            m_q = re.search(r"(\d+)", first_val)
            if m_q:
                item.quality = int(m_q.group(1))
        elif pname == "armour":
            m_n = re.search(r"(\d+)", first_val.replace(",", ""))
            if m_n:
                item.armour = int(m_n.group(1))
        elif pname in ("evasion rating", "evasion"):
            m_n = re.search(r"(\d+)", first_val.replace(",", ""))
            if m_n:
                item.evasion = int(m_n.group(1))
        elif pname == "energy shield":
            m_n = re.search(r"(\d+)", first_val.replace(",", ""))
            if m_n:
                item.energy_shield = int(m_n.group(1))
        elif pname == "spirit":
            m_n = re.search(r"(\d+)", first_val.replace(",", ""))
            if m_n:
                item.spirit_base = int(m_n.group(1))
        elif "chance to block" in pname:
            m_f = re.search(r"(\d+(?:\.\d+)?)", first_val)
            if m_f:
                item.block_chance = float(m_f.group(1))
        elif pname == "physical damage":
            rng = _parse_damage_range(first_val)
            if rng:
                phys_avg += (rng[0] + rng[1]) / 2.0
        elif pname in ("elemental damage", "fire damage", "cold damage", "lightning damage"):
            for tup in values:
                if isinstance(tup, (list, tuple)) and tup:
                    rng = _parse_damage_range(str(tup[0]))
                    if rng:
                        ele_avg += (rng[0] + rng[1]) / 2.0
        elif pname == "attacks per second":
            m_f = re.search(r"(\d+(?:\.\d+)?)", first_val)
            if m_f:
                item.aps = float(m_f.group(1))
        elif "critical" in pname and "chance" in pname:
            m_f = re.search(r"(\d+(?:\.\d+)?)", first_val)
            if m_f:
                item.crit_chance = float(m_f.group(1))
        elif pname == "waystone tier":
            m_n = re.search(r"(\d+)", first_val)
            if m_n:
                item.waystone_tier = int(m_n.group(1))
                item.slot = "waystone"
                item.item_class = "Waystones"
        elif pname == "waystone drop chance":
            m_n = re.search(r"(\d+)", first_val)
            if m_n:
                item.waystone_drop_chance = int(m_n.group(1))

    if item.aps and (phys_avg > 0 or ele_avg > 0):
        item.pdps = round(phys_avg * item.aps, 1) if phys_avg > 0 else 0.0
        item.edps = round(ele_avg * item.aps, 1) if ele_avg > 0 else 0.0
        item.total_dps = round((phys_avg + ele_avg) * item.aps, 1)

    # Parse requirements
    for req in raw.get("requirements") or []:
        if not isinstance(req, dict):
            continue
        rname = _clean_ggg_markup(str(req.get("name") or "")).lower()
        values = req.get("values") if isinstance(req.get("values"), list) else []
        first_val = str(values[0][0]) if (values and isinstance(values[0], (list, tuple)) and values[0]) else ""
        m_n = re.search(r"(\d+)", first_val)
        if not m_n:
            continue
        iv = int(m_n.group(1))
        if rname == "level":
            item.req_level = iv
        elif rname in ("str", "strength"):
            item.req_str = iv
        elif rname in ("dex", "dexterity"):
            item.req_dex = iv
        elif rname in ("int", "intelligence"):
            item.req_int = iv

    # Parse modifier arrays through canonicalizer
    for line in raw.get("enchantMods") or []:
        if isinstance(line, str) and line.strip():
            item.enchants.append(_classify_mod_line(line, section="enchant"))
    for line in raw.get("implicitMods") or []:
        if isinstance(line, str) and line.strip():
            item.implicits.append(_classify_mod_line(line, section="implicit"))
    for line in raw.get("runeMods") or []:
        if isinstance(line, str) and line.strip():
            item.rune_mods.append(_classify_mod_line(line, section="rune"))
    for line in raw.get("fracturedMods") or []:
        if isinstance(line, str) and line.strip():
            item.explicits.append(_classify_mod_line(line, section="explicit", adv_fractured=True))
    for line in raw.get("explicitMods") or []:
        if isinstance(line, str) and line.strip():
            item.explicits.append(_classify_mod_line(line, section="explicit"))
    for line in raw.get("desecratedMods") or []:
        if isinstance(line, str) and line.strip():
            item.explicits.append(_classify_mod_line(line, section="explicit"))

    # Synthesize readable raw_text for Waystone scanner & diagnostics
    raw_lines = [f"Item Class: {item.item_class}", f"Rarity: {item.rarity.title()}", item.name]
    if item.base_type and item.base_type != item.name:
        raw_lines.append(item.base_type)
    raw_lines.append("--------")
    for m in item.all_combat_mods:
        raw_lines.append(m.raw_text)
    item.raw_text = "\n".join(raw_lines)
    return item, subslot


def sync_ggg_character_to_companion(
    character_payload: dict[str, Any],
    *,
    build: Poe2BuildProfile | None,
    ledger: Poe2GearLedger,
    character_slot_key: str | None = None,
    lang: str = "en",
    league: str = "Standard",
    other_builds: list[Poe2BuildProfile] | None = None,
) -> Poe2CharacterSyncSummary:
    """Sync equipped gear into `Poe2GearLedger` AND batch-evaluate every gear/Waystone in MainInventory."""
    char_obj = character_payload.get("character") if isinstance(character_payload.get("character"), dict) else character_payload
    cname = str(char_obj.get("name") or character_slot_key or "Default").strip() or "Default"
    cclass = str(char_obj.get("class") or "")
    cleague = str(char_obj.get("league") or league or "Standard")
    clevel = int(char_obj.get("level") or 0)

    equip_raw: list[dict[str, Any]] = []
    bag_raw: list[dict[str, Any]] = []

    if isinstance(char_obj.get("equipment"), list):
        equip_raw.extend(x for x in char_obj["equipment"] if isinstance(x, dict))
    if isinstance(char_obj.get("inventory"), list):
        bag_raw.extend(x for x in char_obj["inventory"] if isinstance(x, dict))
    # Also support unified `items` array partitioned by `inventoryId`
    for entry in (character_payload.get("items") or char_obj.get("items") or []):
        if not isinstance(entry, dict):
            continue
        inv_low = str(entry.get("inventoryId") or "").strip().lower()
        if inv_low in _BAG_INVENTORY_IDS:
            bag_raw.append(entry)
        elif inv_low in _GGG_EQUIP_INVENTORY_IDS:
            equip_raw.append(entry)

    bid = build.id if build is not None else "default"
    target_char = (character_slot_key or cname).strip() or "Default"

    equipped_synced = 0
    for raw_it in equip_raw:
        inv_low = str(raw_it.get("inventoryId") or "").strip().lower()
        if inv_low in _SKIP_INVENTORY_IDS:
            continue
        it, subslot = parse_ggg_api_item(raw_it)
        if it.slot in ("unknown", "currency", "gem", "flask", "charm", "waystone"):
            continue
        ledger.set_equipped(bid, it, character=target_char, subslot=subslot)
        equipped_synced += 1

    # Batch-evaluate every gear & Waystone item inside MainInventory (backpack)
    bag_rows: list[Poe2BagScanRow] = []
    for raw_it in bag_raw:
        it, _ = parse_ggg_api_item(raw_it)
        if it.slot in ("unknown", "currency", "gem", "flask", "charm"):
            continue
        eq_ref = None
        if build is not None and not it.is_waystone:
            eq_list = ledger.get_equipped_list(bid, it.slot, character=target_char)
            if eq_list:
                eq_ref = eq_list[0].item
        ev = evaluate_poe2_item(
            it,
            build=build,
            lang=lang,
            league=cleague,
            other_builds=other_builds,
            equipped_item=eq_ref,
        )
        is_upg = bool(ev.upgrade_comparison is not None and ev.upgrade_comparison.status == "UPGRADE")
        is_deadly = bool(
            ev.waystone_report is not None and ev.waystone_report.danger_level in ("DANGER", "DEADLY")
        )
        bag_rows.append(
            Poe2BagScanRow(
                item=it,
                evaluation=ev,
                x=int(raw_it["x"]) if raw_it.get("x") is not None else None,
                y=int(raw_it["y"]) if raw_it.get("y") is not None else None,
                is_upgrade=is_upg,
                is_deadly_waystone=is_deadly,
            )
        )

    bag_rows.sort(
        key=lambda r: (
            0 if r.is_deadly_waystone else (1 if r.is_upgrade else 2),
            _VERDICT_SORT_ORDER.get(r.evaluation.verdict, 9),
            -r.evaluation.score,
        )
    )

    return Poe2CharacterSyncSummary(
        success=True,
        source="ggg_oauth",
        character_name=cname,
        class_name=cclass,
        league=cleague,
        level=clevel,
        equipped_synced=equipped_synced,
        bag_scanned=len(bag_rows),
        bag_rows=bag_rows,
    )


# =============================================================================
# ZERO-APPROVAL TODAY: PoB2 CHARACTER GEAR & SURVIVAL STATS SYNC
# =============================================================================
def _resolve_pob2_xml(source: str) -> str | None:
    src = (source or "").strip()
    if not src:
        return None
    if "<PathOfBuilding" in src or "<Build " in src:
        return src
    if re.match(r"^https?://(?:www\.)?pobb\.in/[A-Za-z0-9_\-]+", src, re.I):
        raw_url = src.rstrip("/")
        if not raw_url.endswith("/raw"):
            raw_url += "/raw"
        req = urllib.request.Request(raw_url, headers={"User-Agent": "SanctumForge/1.2.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            fetched = resp.read().decode("utf-8", errors="replace").strip()
        return decode_pob2_code(fetched)
    p = Path(src)
    if len(src) < 260 and p.exists() and p.is_file():
        txt = p.read_text(encoding="utf-8", errors="replace").strip()
        if "<PathOfBuilding" in txt or "<Build " in txt:
            return txt
        return decode_pob2_code(txt)
    return decode_pob2_code(src)


def sync_pob2_character_to_companion(
    source: str,
    *,
    build: Poe2BuildProfile | None,
    ledger: Poe2GearLedger,
    progress: Any | None = None,
    character: str = "Default",
) -> Poe2CharacterSyncSummary:
    """Sync worn equipment & real Resistances/Spirit/Attributes from a PoB2 code, pobb.in URL, or XML.

    Works immediately with zero GGG OAuth approval — ideal while waiting for OAuth credentials.
    """
    try:
        xml_text = _resolve_pob2_xml(source)
    except Exception as exc:
        return Poe2CharacterSyncSummary(success=False, source="pob2", error=f"Failed to fetch PoB2 source: {exc}")

    if not xml_text:
        return Poe2CharacterSyncSummary(
            success=False,
            source="pob2",
            error="Could not decode PoB2 share code, pobb.in URL, or XML.",
        )

    try:
        root = ET.fromstring(xml_text)
    except Exception as exc:
        return Poe2CharacterSyncSummary(success=False, source="pob2", error=f"Invalid PoB2 XML: {exc}")

    build_el = root.find("Build")
    cls = (build_el.attrib.get("className") if build_el is not None else "") or ""
    asc = (build_el.attrib.get("ascendClassName") if build_el is not None else "") or ""
    if asc.lower() == "none":
        asc = ""
    level = 0
    if build_el is not None:
        try:
            level = int(float(build_el.attrib.get("level") or 0))
        except ValueError:
            level = 0

    # 1. Extract real character survival stats from <PlayerStat>
    stats: dict[str, float] = {}
    if build_el is not None:
        stat_map = {
            "fireresist": "fire_res",
            "coldresist": "cold_res",
            "lightningresist": "lightning_res",
            "chaosresist": "chaos_res",
            "str": "str_have",
            "dex": "dex_have",
            "int": "int_have",
            "spirit": "spirit_avail",
            "maxspirit": "spirit_avail",
        }
        for ps in build_el.findall("PlayerStat"):
            sname = (ps.attrib.get("stat") or "").strip().lower()
            target_k = stat_map.get(sname)
            if not target_k:
                continue
            try:
                stats[target_k] = float(ps.attrib.get("value") or 0)
            except ValueError:
                continue

    # 2. Extract equipped items from active <ItemSet> (or all <Item> entries as fallback)
    items_el = root.find("Items")
    by_id: dict[str, str] = {}
    slot_assignments: list[tuple[str, str | None, str]] = []  # (slot, subslot, raw_text)

    if items_el is not None:
        for it_el in items_el.findall("Item"):
            iid = (it_el.attrib.get("id") or "").strip()
            txt = (it_el.text or "").strip()
            if iid and txt:
                by_id[iid] = txt

        active_set_id = (items_el.attrib.get("activeItemSet") or "1").strip()
        item_sets = items_el.findall("ItemSet")
        chosen_set = None
        for iset in item_sets:
            if (iset.attrib.get("id") or "").strip() == active_set_id:
                chosen_set = iset
                break
        if chosen_set is None and item_sets:
            chosen_set = item_sets[0]

        if chosen_set is not None:
            for sl_el in chosen_set.findall("Slot"):
                sl_name = (sl_el.attrib.get("name") or "").strip().lower()
                iid = (sl_el.attrib.get("itemId") or "").strip()
                if not iid or iid == "0" or iid not in by_id:
                    continue
                if sl_name not in _POB2_SLOT_MAP:
                    continue
                base_slot, subslot = _POB2_SLOT_MAP[sl_name]
                slot_assignments.append((base_slot, subslot, by_id[iid]))

        # Fallback when PoB2 XML has <Item> nodes without <ItemSet>/<Slot> mappings
        if not slot_assignments:
            for txt in by_id.values():
                slot_assignments.append(("auto", None, txt))

    bid = build.id if build is not None else "default"
    ch_name = (character or "Default").strip() or "Default"
    equipped_synced = 0
    warnings: list[str] = []

    for mapped_slot, subslot, raw_txt in slot_assignments:
        norm_txt = raw_txt
        if "Item Class:" not in norm_txt and "Rarity:" in norm_txt:
            norm_txt = "Item Class: Unknown\n" + norm_txt
        parsed = parse_poe2_clipboard(norm_txt)
        if mapped_slot == "offhand":
            _, inf_slot = _infer_class_and_slot_from_text(parsed.base_type, parsed.name, fallback_slot="shield")
            parsed.slot = inf_slot if inf_slot in ("quiver", "shield", "focus", "sceptre", "weapon") else "shield"
        elif mapped_slot != "auto":
            parsed.slot = mapped_slot
        elif parsed.slot == "unknown":
            _, inf_slot = _infer_class_and_slot_from_text(parsed.base_type, parsed.name, fallback_slot="unknown")
            parsed.slot = inf_slot

        if parsed.slot in ("unknown", "currency", "gem", "flask", "charm", "waystone"):
            continue
        ledger.set_equipped(bid, parsed, character=ch_name, subslot=subslot)
        equipped_synced += 1

    if progress is not None and stats and hasattr(progress, "set_poe2_survival_stats"):
        try:
            existing = progress.get_poe2_survival_stats(ch_name) if hasattr(progress, "get_poe2_survival_stats") else {}
            merged = dict(existing or {})
            merged.update(stats)
            progress.set_poe2_survival_stats(merged, character=ch_name)
        except Exception:
            pass

    if equipped_synced == 0:
        warnings.append("No equipped gear items found in PoB2 XML.")

    return Poe2CharacterSyncSummary(
        success=True,
        source="pob2",
        character_name=ch_name,
        class_name=cls,
        ascendancy=asc,
        level=level,
        equipped_synced=equipped_synced,
        survival_stats=stats,
        warnings=warnings,
    )
