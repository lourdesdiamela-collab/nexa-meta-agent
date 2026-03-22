# 🚀 Guía de Configuración Rápida — NEXA Meta Ads Agent

**Tiempo estimado: 20-30 minutos**
Esta guía te lleva de cero a tener el agente funcionando en tu computadora.

---

## Antes de empezar, vas a necesitar:

- [ ] Una computadora con Python instalado (si no lo tenés: https://python.org/downloads)
- [ ] Tu cuenta de Meta Business Manager con campañas activas
- [ ] El token de tu bot de Telegram (si no tenés bot, te explico cómo crear uno)
- [ ] Una cuenta en Anthropic para la API key (https://console.anthropic.com)

---

## Paso 1 — Descargar el proyecto

Abrí una terminal (CMD o PowerShell en Windows) y ejecutá:

```bash
cd C:\Users\TuUsuario  # O donde quieras guardar el proyecto
```

Si recibiste el proyecto como archivo .zip, descomprimilo en esa carpeta.

---

## Paso 2 — Instalar Python (si no lo tenés)

1. Andá a https://python.org/downloads
2. Descargá Python 3.11 o superior
3. Durante la instalación, tildá la opción **"Add Python to PATH"**
4. Verificá que se instaló: `python --version`

---

## Paso 3 — Instalar las dependencias del agente

```bash
cd nexa-meta-agent
pip install -r requirements.txt
```

Esto puede tardar unos minutos la primera vez.

---

## Paso 4 — Configurar tus credenciales

1. Copiá el archivo de ejemplo:
   ```bash
   copy .env.example .env
   ```
2. Abrí el archivo `.env` con el Bloc de notas
3. Completá estos valores (los explicamos abajo):

```
ANTHROPIC_API_KEY=     ← Tu API key de Anthropic
TELEGRAM_BOT_TOKEN=    ← El token de tu bot de Telegram
TELEGRAM_CHAT_ID=      ← Tu número de chat con el bot
META_APP_ID=           ← ID de tu app de Meta
META_APP_SECRET=       ← Secret de tu app de Meta
META_ACCESS_TOKEN=     ← Token de acceso de Meta
META_AD_ACCOUNT_ID=    ← ID de tu cuenta publicitaria
```

### ¿Cómo consigo cada cosa?

**API Key de Anthropic:**
1. Andá a https://console.anthropic.com
2. Creá una cuenta (o iniciá sesión)
3. Andá a "API Keys" y creá una nueva
4. Copiala — empieza con `sk-ant-...`

**Token del Bot de Telegram:**
1. En Telegram, buscá el usuario `@BotFather`
2. Enviá el mensaje `/newbot`
3. Elegí un nombre para el bot (ej: "NEXA Agente")
4. Elegí un username (ej: `nexa_ads_bot`)
5. BotFather te va a dar el token — copialo

**Tu Chat ID de Telegram:**
1. Hablale a tu bot (enviá cualquier mensaje como "hola")
2. Abrí esta URL en el navegador (reemplazando TU_TOKEN): `https://api.telegram.org/botTU_TOKEN/getUpdates`
3. Buscá el número que aparece en `"id":` dentro de `"chat":` — ese es tu Chat ID

**Credenciales de Meta:**
→ Ver el README.md para las instrucciones detalladas con imágenes.
El proceso toma unos 10 minutos.

---

## Paso 5 — Inicializar la base de datos

```bash
python database/init_db.py
```

Deberías ver: `✅ Base de datos inicializada correctamente.`

---

## Paso 6 — Hacer un test primero

Antes de activar el modo real, probá en modo simulación:

Verificá que en tu `.env` tenés: `DRY_RUN=true`

```bash
python main_local.py
```

El agente va a arrancar y enviarte un mensaje por Telegram. Respondé con `/test` para ver qué haría sin tocar nada real.

---

## Paso 7 — Activar el modo real

Cuando estés listo y el test funcionó bien:

1. Abrí `.env`
2. Cambiá `DRY_RUN=true` a `DRY_RUN=false`
3. Reiniciá el agente: Ctrl+C en la terminal y volvé a ejecutar `python main_local.py`

🔴 **En modo real el agente va a pausar anuncios de verdad. Asegurate de que las credenciales de Meta son correctas.**

---

## El agente está corriendo. ¿Qué pasa ahora?

- Cada 2 horas revisa tus campañas automáticamente
- A las 8:00 AM te envía el reporte del día
- Si pausa algún anuncio, te avisa por Telegram al instante
- Podés hablarle en cualquier momento con los comandos o preguntas en texto libre

---

## Para dejarlo corriendo 24/7 en tu computadora

El agente corre mientras la terminal esté abierta. Para que siga funcionando cuando cerrás la PC, necesitás hacerle deploy en Railway (ver README.md).

---

## ¿Algo salió mal?

**El bot no me respondió:**
- Verificá que el `TELEGRAM_BOT_TOKEN` es correcto
- Verificá que el `TELEGRAM_CHAT_ID` es tu ID, no el del bot
- Revisá los mensajes de error en la terminal

**Error al conectar con Meta:**
- El token puede haber expirado — generá uno nuevo desde Graph API Explorer
- Verificá que el `META_AD_ACCOUNT_ID` tiene el formato `act_XXXXXXXXXX`

**La terminal muestra errores de Python:**
- Verificá que instalaste todas las dependencias: `pip install -r requirements.txt`
- Verificá que tu Python es 3.11 o superior: `python --version`

**Necesitás ayuda:**
Enviá un mensaje por Telegram con el texto del error y contactá al equipo técnico.
