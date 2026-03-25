"""
oauth_helper.py -- Obtiene META_ACCESS_TOKEN via OAuth 2.0 (localhost callback)
Uso: python oauth_helper.py
"""

import http.server
import threading
import webbrowser
import urllib.parse
import urllib.request
import urllib.error
import json
import re
import sys
from pathlib import Path

ENV_FILE = Path(__file__).parent / ".env"

# Load from .env
_env = {}
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            k, _, v = line.partition("=")
            _env[k.strip()] = v.strip()

APP_ID = _env.get("META_APP_ID", "")
REDIRECT_URI = "http://localhost:8888/callback"
SCOPES = "ads_management,ads_read"

received_token = None
server_should_stop = threading.Event()


class OAuthHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # silence server logs

    def do_GET(self):
        global received_token
        if self.path.startswith("/callback"):
            # Token comes in the URL fragment (implicit flow) -- served via JS
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            html = """<!DOCTYPE html><html><body>
<script>
var params = {};
var hash = window.location.hash.substring(1);
hash.split('&').forEach(function(p) { var kv = p.split('='); params[kv[0]] = decodeURIComponent(kv[1]||''); });
if (params.access_token) {
  fetch('/save?token=' + encodeURIComponent(params.access_token))
    .then(function() { document.body.innerText = 'Token recibido. Podes cerrar esta pestana.'; });
} else {
  document.body.innerText = 'Error: ' + (params.error_description || params.error || 'No se recibio token');
}
</script>
<p>Procesando...</p>
</body></html>"""
            self.wfile.write(html.encode("utf-8"))
        elif self.path.startswith("/save"):
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            token = qs.get("token", [""])[0]
            if token:
                received_token = token
                server_should_stop.set()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()


def get_ad_accounts(token):
    url = (
        "https://graph.facebook.com/me/adaccounts"
        f"?fields=id,name,account_status&access_token={token}"
    )
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.loads(resp.read())


def update_env(key, value):
    text = ENV_FILE.read_text(encoding="utf-8")
    pattern = rf"^({re.escape(key)}=).*$"
    replacement = rf"\g<1>{value}"
    new_text = re.sub(pattern, replacement, text, flags=re.MULTILINE)
    if new_text == text:
        new_text = text.rstrip("\n") + f"\n{key}={value}\n"
    ENV_FILE.write_text(new_text, encoding="utf-8")
    print(f"  [OK] {key} guardado en .env")


def main():
    print("\n=== Nexa Meta Ads - OAuth Helper ===\n")

    if not APP_ID:
        print("ERROR: META_APP_ID no encontrado en .env")
        sys.exit(1)

    server = http.server.HTTPServer(("localhost", 8888), OAuthHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.daemon = True
    thread.start()

    print("Servidor escuchando en http://localhost:8888")

    url = (
        f"https://www.facebook.com/dialog/oauth"
        f"?client_id={APP_ID}"
        f"&redirect_uri={urllib.parse.quote(REDIRECT_URI, safe='')}"
        f"&scope={urllib.parse.quote(SCOPES, safe='')}"
        f"&response_type=token"
    )

    print("Abriendo navegador para autorizacion Meta...")
    print(f"  {url}")

    webbrowser.open(url)
    print("\nEsperando que el usuario autorice en el navegador...")
    server_should_stop.wait(timeout=300)

    server.shutdown()

    if not received_token:
        print("\n[ERROR] No se recibio token (timeout o error). Abortando.")
        sys.exit(1)

    print(f"\n[OK] Token recibido:\n  {received_token[:40]}...\n")

    # Get Ad Accounts
    print("Obteniendo Ad Accounts asociados a la cuenta...")
    try:
        data = get_ad_accounts(received_token)
        accounts = data.get("data", [])
    except Exception as e:
        print(f"[WARN] Error al consultar ad accounts: {e}")
        print("[WARN] Guardando token de todas formas.")
        update_env("META_ACCESS_TOKEN", received_token)
        print("\nAgrega META_AD_ACCOUNT_ID manualmente al .env")
        sys.exit(0)

    if not accounts:
        print("[WARN] No se encontraron Ad Accounts. Guardando solo el token.")
        update_env("META_ACCESS_TOKEN", received_token)
        print("\nAgrega META_AD_ACCOUNT_ID manualmente al .env")
        sys.exit(0)

    print("\nAd Accounts encontrados:")
    for i, acc in enumerate(accounts):
        status = "activa" if acc.get("account_status") == 1 else "inactiva"
        print(f"  [{i}] {acc['id']}  --  {acc['name']}  ({status})")

    if len(accounts) == 1:
        selected = accounts[0]
        print(f"\nSe usara la unica cuenta disponible: {selected['id']}")
    else:
        while True:
            try:
                idx = int(input("\n?Cual cuenta usar? Ingresa el numero: "))
                selected = accounts[idx]
                break
            except (ValueError, IndexError):
                print("Numero invalido, intenta de nuevo.")

    ad_account_id = selected["id"]
    print(f"\nAd Account seleccionado: {ad_account_id}")

    print("\nGuardando credenciales en .env...")
    update_env("META_ACCESS_TOKEN", received_token)
    update_env("META_AD_ACCOUNT_ID", ad_account_id)

    print("\n[LISTO] Ahora podes correr: python main_local.py\n")


if __name__ == "__main__":
    main()
