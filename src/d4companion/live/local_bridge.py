from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from d4companion.builds import ImportResult, import_build, parse_build_text
from d4companion.builds.d4builds_importer import parse_d4builds_dom
from d4companion.builds.loader import load_build_profile
from d4companion.builds.maxroll_importer import is_maxroll_url
from d4companion.builds.mobalytics_importer import (
    _extract_state_from_next_f_chunks,
    enrich_build_dict_from_mobalytics_dom_or_text,
    extract_mobalytics_preloaded_state,
    is_mobalytics_url,
    parse_mobalytics_state,
    state_matches_url_slug,
)
from d4companion.paths import get_poe2_builds_dir
from d4companion.poe2.importers import (
    Poe2ImportResult,
    import_poe2_build,
    import_poe2_from_bridge_payload,
    is_poe2_url,
)
from d4companion.poe2.oauth_sync import POE2_OAUTH_CALLBACK_PATH, render_oauth_callback_html

DEFAULT_BRIDGE_PORT = 18444
_MAX_BODY_BYTES = 24 * 1024 * 1024  # 24 MB cap (holds Mobalytics __PRELOADED_STATE__ + DOM)


def generate_bookmarklet_js(port: int = DEFAULT_BRIDGE_PORT) -> str:
    """Generate a compact 1-click browser bookmarklet for sending the user's open build page
    directly to D4 Build Companion's localhost bridge (100% user-triggered, zero Cloudflare bypass)."""
    js = (
        "javascript:(async function(){"
        f"const u='http://127.0.0.1:{int(port)}/import-build';"
        "const t=document.title||'Imported Build';"
        "const txt=(document.body&&document.body.innerText)||'';"
        "const hn=location.hostname;"
        "const isD4B=hn.includes('d4builds.gg');"
        "const isMob=hn.includes('mobalytics.gg');"
        "const isMaxPoe2=hn.includes('maxroll.gg')&&location.pathname.includes('/poe2');"
        "let st=null;"
        "if(isMob){try{st=window.__PRELOADED_STATE__||window.__APOLLO_STATE__||window.__NEXT_DATA__||(Array.isArray(window.__next_f)?{__next_f:window.__next_f}:null);}catch(_){st=null;}}"
        "else if(isMaxPoe2){try{st=window.__NEXT_DATA__||null;}catch(_){st=null;}}"
        "let h=(isD4B||isMob||isMaxPoe2)?document.documentElement.outerHTML:'';"
        "if(h.length>6000000){h=h.replace(/<svg[\\s\\S]*?<\\/svg>/gi,'');}"
        "const av=(isMob&&document.querySelector('[role=\"tab\"][aria-selected=\"true\"][data-key]')?.getAttribute('data-key'))||'';"
        "const toast=m=>{const d=document.createElement('div');"
        "d.textContent=m;d.style.cssText='position:fixed;top:18px;right:18px;z-index:2147483647;"
        "background:#171412;color:#ecc77d;border:1px solid #cfa254;padding:10px 16px;border-radius:8px;"
        "font:600 13px Segoe UI,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.6)';"
        "document.body.appendChild(d);setTimeout(()=>d.remove(),4500);};"
        "try{"
        "let body;"
        "try{body=JSON.stringify({url:location.href,title:t,text:txt,html:h,state:st,active_variant_id:av});}"
        "catch(_){body=JSON.stringify({url:location.href,title:t,text:txt,html:h,active_variant_id:av});}"
        "const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body});"
        "const j=await r.json();"
        "if(j.ok){"
        "const pts=[j.slots+' slots',j.skills?j.skills+' skills':'',j.paragon?j.paragon+' paragon':''].filter(Boolean).join(', ');"
        "toast('SanctumForge: Imported '+j.name+' ('+pts+')!');"
        "}"
        "else{toast('SanctumForge Error: '+(j.error||'Failed'));}"
        "}catch(e){"
        "try{await navigator.clipboard.writeText(txt);toast('SanctumForge offline - copied page text! Paste in app.');}"
        "catch(_){alert('Start SanctumForge first, or press Ctrl+A then Ctrl+C.');}"
        "}"
        "})();"
    )
    return js


def import_from_bridge_payload(
    payload: dict[str, Any],
    builds_dir: Path,
) -> ImportResult:
    """Convert a browser bookmarklet JSON payload into a saved BuildProfile YAML."""
    url = str(payload.get("url") or "").strip()
    title = str(payload.get("title") or "").strip()
    text = str(payload.get("text") or "").strip()
    raw_html = str(payload.get("html") or "").strip()
    raw_state = payload.get("state") if isinstance(payload.get("state"), dict) else None
    active_vid = str(payload.get("active_variant_id") or "").strip()

    # Clean site suffix from browser tab title
    clean_title = title
    for sep in (" - ", " | ", " · ", " – "):
        if sep in clean_title:
            clean_title = clean_title.split(sep, 1)[0].strip()
    override = clean_title or None

    # 1. Maxroll URL -> use native Maxroll v3 extractor (gives full Skills + 21x21 Paragon + Mercenary + Talisman!)
    if url and is_maxroll_url(url):
        res = import_build(url, builds_dir=builds_dir)
        if res.success:
            return res

    # 2. D4Builds DOM captured right inside user's browser tab -> parse locally with zero headless spawn!
    if raw_html and ("builder__gear__item" in raw_html or "builder__stats__group" in raw_html):
        import yaml

        data, warns, err = parse_d4builds_dom(raw_html, url=url)
        if data and not err:
            if override:
                data["name"] = override
            out_dir = Path(builds_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / f"{data['id']}.yaml"
            out_path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
            return ImportResult(
                success=True,
                profile=load_build_profile(out_path),
                output_path=out_path,
                source_kind="d4builds",
                warnings=warns,
            )

    # 3. Mobalytics structured state (__PRELOADED_STATE__, __APOLLO_STATE__, __NEXT_DATA__, or Next.js RSC __next_f)
    moba_state = raw_state
    if isinstance(moba_state, dict) and isinstance(moba_state.get("__next_f"), list):
        chunks = [
            str(entry[1])
            for entry in moba_state["__next_f"]
            if isinstance(entry, list) and len(entry) >= 2 and isinstance(entry[1], str)
        ]
        moba_state = _extract_state_from_next_f_chunks(chunks)
    if moba_state is None and raw_html and (
        is_mobalytics_url(url)
        or "userGeneratedDocumentBy" in raw_html
        or "__PRELOADED_STATE__" in raw_html
        or "__next_f" in raw_html
    ):
        moba_state = extract_mobalytics_preloaded_state(raw_html)

    moba_spa_stale = False
    if moba_state is not None and (is_mobalytics_url(url) or "mobalytics.gg" in url.lower() or "buildVariants" in json.dumps(moba_state)[:200000]):
        if state_matches_url_slug(moba_state, url):
            import yaml

            data, warns, err = parse_mobalytics_state(
                state=moba_state,
                url=url,
                override_name=None,
                active_variant_id=active_vid,
                html_text=raw_html,
                fallback_text=text,
            )
            if data and not err:
                if data.get("name") == "Mobalytics Imported Build" and override:
                    data["name"] = override
                out_dir = Path(builds_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                out_path = out_dir / f"{data['id']}.yaml"
                out_path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
                return ImportResult(
                    success=True,
                    profile=load_build_profile(out_path),
                    output_path=out_path,
                    source_kind="mobalytics",
                    warnings=warns,
                )
        else:
            moba_spa_stale = True

    # 4. Visible text from Mobalytics (text-only / old bookmarklet / SPA nav) / Icy Veins / Wowhead / any guide tab
    if text:
        if is_mobalytics_url(url) or "mobalytics.gg" in url.lower():
            import yaml

            data, warns = parse_build_text(text, default_name=override or "Mobalytics Imported Build")
            data = enrich_build_dict_from_mobalytics_dom_or_text(data, text=text, html_text=raw_html)
            if url:
                data["description"] = f"Imported from Mobalytics: {url}"
            if moba_spa_stale:
                warns.append(
                    "Mobalytics preloaded state belonged to a previous page (SPA navigation). "
                    "Refresh the build page (F5) and click the bookmarklet again for full 21x21 Paragon coordinates."
                )
            elif moba_state is None:
                warns.append(
                    "Bookmarklet sent text-only payload. Re-copy the updated 1-Click Bookmarklet in SanctumForge "
                    "to capture full Mobalytics Skill Tree & 21x21 Paragon board coordinates."
                )
            if data.get("slots") or data.get("skills") or data.get("paragon"):
                out_dir = Path(builds_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                out_path = out_dir / f"{data['id']}.yaml"
                out_path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
                return ImportResult(
                    success=True,
                    profile=load_build_profile(out_path),
                    output_path=out_path,
                    source_kind="mobalytics",
                    warnings=warns,
                )
        return import_build(text, builds_dir=builds_dir, override_name=override)

    return ImportResult(success=False, error="Browser sent empty page payload.")


class LocalImportBridge:
    """Strictly localhost-only (127.0.0.1) HTTP bridge receiving 1-click bookmarklet imports for D4 & PoE 2."""

    def __init__(
        self,
        builds_dir: Path,
        on_imported: Callable[[ImportResult], None] | None = None,
        port: int = DEFAULT_BRIDGE_PORT,
        poe2_builds_dir: Path | None = None,
        on_poe2_imported: Callable[[Poe2ImportResult], None] | None = None,
        on_poe2_oauth_callback: Callable[[dict[str, str]], tuple[bool, str]] | None = None,
    ) -> None:
        self.builds_dir = builds_dir
        self.poe2_builds_dir = poe2_builds_dir or get_poe2_builds_dir()
        self.on_imported = on_imported
        self.on_poe2_imported = on_poe2_imported
        self.on_poe2_oauth_callback = on_poe2_oauth_callback
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def bound_port(self) -> int:
        return self.port

    def start(self) -> bool:
        if self._server is not None:
            return True
        bridge_ref = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: Any) -> None:
                return  # Keep console clean

            def _send_cors_headers(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")

            def _send_json(self, code: int, obj: dict[str, Any]) -> None:
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self._send_cors_headers()
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                parsed_url = urllib.parse.urlparse(self.path)
                req_path = parsed_url.path.rstrip("/")
                if req_path == "/health":
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "app": "d4companion",
                            "brand": "SanctumForge",
                            "games": ["d4", "poe2"],
                            "port": bridge_ref.port,
                        },
                    )
                elif req_path == POE2_OAUTH_CALLBACK_PATH:
                    q = {k: v[0] for k, v in urllib.parse.parse_qs(parsed_url.query).items() if v}
                    cb = bridge_ref.on_poe2_oauth_callback
                    if cb is None:
                        ok, msg = False, "No active GGG OAuth sign-in session in SanctumForge."
                    else:
                        try:
                            ok, msg = cb(q)
                        except Exception as exc:
                            ok, msg = False, str(exc)
                    body = render_oauth_callback_html(ok, msg).encode("utf-8")
                    self.send_response(200 if ok else 400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send_json(404, {"ok": False, "error": "Not found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path.rstrip("/") != "/import-build":
                    self._send_json(404, {"ok": False, "error": "Not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > _MAX_BODY_BYTES:
                        self._send_json(400, {"ok": False, "error": "Invalid payload size."})
                        return
                    raw = self.rfile.read(length).decode("utf-8", errors="replace")
                    payload = json.loads(raw)
                    if not isinstance(payload, dict):
                        self._send_json(400, {"ok": False, "error": "JSON object required."})
                        return
                    url = str(payload.get("url") or "").strip()
                    game_hint = str(payload.get("game") or "").strip().lower()
                    if game_hint == "poe2" or is_poe2_url(url):
                        res2 = import_poe2_from_bridge_payload(
                            payload,
                            builds_dir=bridge_ref.poe2_builds_dir,
                        )
                        if res2.success and res2.profile is not None:
                            if bridge_ref.on_poe2_imported is not None:
                                try:
                                    bridge_ref.on_poe2_imported(res2)
                                except Exception:
                                    pass
                            self._send_json(
                                200,
                                {
                                    "ok": True,
                                    "game": "poe2",
                                    "id": res2.profile.id,
                                    "name": res2.profile.name,
                                    "slots": len(res2.profile.slots),
                                    "skills": len(res2.profile.skill_groups),
                                },
                            )
                        else:
                            self._send_json(422, {"ok": False, "error": res2.error or "Could not parse PoE 2 build."})
                        return

                    res = import_from_bridge_payload(payload, bridge_ref.builds_dir)
                    if res.success and res.profile is not None:
                        if bridge_ref.on_imported is not None:
                            try:
                                bridge_ref.on_imported(res)
                            except Exception:
                                pass
                        sk_cnt = 0
                        if res.profile.skills is not None:
                            sk_cnt = len(res.profile.skills.allocations) or len(res.profile.skills.skill_bar)
                        par_cnt = len(res.profile.paragon.boards) if res.profile.paragon is not None else 0
                        self._send_json(
                            200,
                            {
                                "ok": True,
                                "id": res.profile.id,
                                "name": res.profile.name,
                                "slots": len(res.profile.slots),
                                "skills": sk_cnt,
                                "paragon": par_cnt,
                            },
                        )
                    else:
                        self._send_json(422, {"ok": False, "error": res.error or "Could not parse build."})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})

        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", self.port), _Handler)
            self._server.daemon_threads = True
            self.port = int(self._server.server_address[1])
            self._thread = threading.Thread(
                target=self._server.serve_forever, name="d4-local-bridge", daemon=True
            )
            self._thread.start()
            self.error = None
            return True
        except Exception as exc:
            self.error = str(exc)
            self._server = None
            return False

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._thread = None
