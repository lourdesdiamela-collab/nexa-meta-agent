"""
oauth_helper.py — Obtiene META_ACCESS_TOKEN y META_AD_ACCOUNT_ID via OAuth 2.0
Uso: python oauth_helper.py
"""

import http.server
import threading
import webbrowser
import urllib.parse
import urllib.request
import json
import os
import re
import sys
from pathlib import Path

# ── Configuración ────────────────────────────────────────────────────────────
APP_ID = "2049934992400396"
REDIRECT_URI = "http://localhost:8888/callback"
SCOPES = "ads_management,ads_read"
PORT = 8888
ENV_FILE = Path(__file__).parent / ".env"

# ── Estado compartido entre threads ──────────────────────────────────────────
received_token = None
server_should_stop = threading.Event()

# ── HTML de la página callback ────────────────────────────────────────────────
CALLBACK_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Nexa — Autorización Meta</title>
<style>
  body { font-family: sans-serif; display:flex; align-items:center;
         justify-content:center; height:100vh; margin:0; background:#f0f2f5; }
  .box { background:#fff; padding:2rem 3rem; border-radius:12px;
         box-shadow:0 2px 12px rgba(0,0,0,.15); text-align:center; }
  h2 { color:#1877f2; margin-bottom:.5rem; }
  p  { color:#555; }
</style>
</head>
<body>
<div class="box">
  <h2>Nexa Meta Ads</h2>
  <p id="msg">Procesando autorización...</p>
</div>
<script>
(function() {
  var hash = window.location.hash;
  var params = {};
  hash.replace(/^#/, '').split('&').forEach(function(part) {
    var kv = part.split('=');
    params[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1] || '');
  });

  if (params.access_token) {
    fetch('/token', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({access_token: params.access_token})
    }).then(function() {
      document.getElementById('msg').textContent =
        '✅ Token recibido. Podés cerrar esta pestaña.';
    });
  } else if (params.error) {
    document.getElementById('msg').textContent =
      '❌ Error: ' + (params.error_description || params.error);
    fetch('/token', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({error: params.error_description || params.error})
    });
  } else {
    document.getElementById('msg').textContent =
      '⚠️ No se recibió token. Verificá los permisos e intentá de nuevo.';
  }
})();
</script>
</body>
</html>"""


class OAuthHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # silenciar logs HTTP

    def do_GET(self):
        if self.path.startswith("/callback"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(CALLBACK_HTML.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        global received_token
        if self.path == "/token":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            received_token = data.get("access_token")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
            server_should_stop.set()
        else:
            self.send_response(404)
            self.end_headers()


def build_oauth_url():
    params = urllib.parse.urlencode({
        "client_id": APP_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "response_type": "token",
    })
    return f"https://www.facebook.com/dialog/oauth?{params}"


def get_ad_accounts(token):
    url = (
        f"https://graph.facebook.com/me/adaccounts"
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
        # La clave no existe, agregarla al final
        new_text = text.rstrip("\n") + f"\n{key}={value}\n"
    ENV_FILE.write_text(new_text, encoding="utf-8")
    print(f"  ✔  {key} guardado en .env")


def main():
    print("\n=== Nexa Meta Ads — OAuth Helper ===\n")

    # Iniciar servidor
    server = http.server.HTTPServer(("127.0.0.1", PORT), OAuthHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    print(f"Servidor escuchando en http://localhost:{PORT}")

    # Abrir navegador
    url = build_oauth_url()
    print(f"Abriendo navegador para autorización Meta...\n  {url}\n")
    webbrowser.open(url)

    print("Esperando que el usuario autorice en el navegador...")
    server_should_stop.wait(timeout=300)  # 5 min de timeout

    server.shutdown()

    if not received_token:
        print("\n❌ No se recibió token (timeout o error). Abortando.")
        sys.exit(1)

    print(f"\n✅ Token recibido:\n  {received_token[:40]}...\n")

    # Obtener Ad Accounts
    print("Obteniendo Ad Accounts asociados a la cuenta...")
    try:
        data = get_ad_accounts(received_token)
    except Exception as e:
        print(f"❌ Error al consultar ad accounts: {e}")
        sys.exit(1)

    accounts = data.get("data", [])
    if not accounts:
        print("⚠️  No se encontraron Ad Accounts. Guardando solo el token.")
        update_env("META_ACCESS_TOKEN", received_token)
        print("\nAgregá META_AD_ACCOUNT_ID manualmente al .env")
        sys.exit(0)

    print("\nAd Accounts encontrados:")
    for i, acc in enumerate(accounts):
        status = "activa" if acc.get("account_status") == 1 else "inactiva"
        print(f"  [{i}] {acc['id']}  —  {acc['name']}  ({status})")

    # Seleccionar cuenta
    if len(accounts) == 1:
        selected = accounts[0]
        print(f"\nSe usará la única cuenta disponible: {selected['id']}")
    else:
        while True:
            try:
                idx = int(input("\n¿Cuál cuenta usar? Ingresá el número: "))
                selected = accounts[idx]
                break
            except (ValueError, IndexError):
                print("Número inválido, intentá de nuevo.")

    ad_account_id = selected["id"]  # ya viene como "act_XXXXXXX"
    print(f"\nAd Account seleccionado: {ad_account_id}")

    # Guardar en .env
    print("\nGuardando credenciales en .env...")
    update_env("META_ACCESS_TOKEN", received_token)
    update_env("META_AD_ACCOUNT_ID", ad_account_id)

    print("\n🎉 Listo. Ahora podés correr: python main_local.py\n")


if __name__ == "__main__":
    main()
