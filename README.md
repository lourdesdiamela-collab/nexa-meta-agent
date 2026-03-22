# 🤖 NEXA Meta Ads Agent

**Agente autónomo de IA que cuida tus campañas de Meta Ads las 24 horas.**

El agente monitorea tus anuncios de Facebook/Instagram cada 2 horas, pausa automáticamente los que no están funcionando bien, y te mantiene informado por Telegram. Todo dentro de un límite de seguridad de **$10 USD/día**.

---

## ¿Qué hace exactamente?

| Función | Descripción |
|---|---|
| 🔍 Monitoreo | Revisa todas las campañas cada 2 horas |
| ❌ Pausa inteligente | Pausa anuncios con bajo CTR, alto CPM o sin conversiones |
| 💰 Control de gasto | Pausa todo automáticamente si el gasto llega a $10 USD |
| 📊 Reporte diario | Te envía un resumen a las 8:00 AM por Telegram |
| ⚠️ Alertas | Te avisa cuando algo requiere tu atención |
| 💬 Chat en lenguaje natural | Podés preguntarle cosas como "¿cuánto gasté hoy?" |

---

## Requisitos previos

- Python 3.11 o superior
- Cuenta de Meta Business con campañas activas
- Bot de Telegram (podés usar uno ya existente)
- API key de Anthropic (Claude)

---

## Instalación paso a paso

### 1. Clonar el proyecto

```bash
git clone <url-del-repo>
cd nexa-meta-agent
```

### 2. Crear un entorno virtual (recomendado)

```bash
python -m venv venv

# En Windows:
venv\Scripts\activate

# En Mac/Linux:
source venv/bin/activate
```

### 3. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 4. Configurar las credenciales

```bash
cp .env.example .env
```

Abrí el archivo `.env` con un editor de texto y completá todos los valores. Ver sección "Cómo obtener credenciales" más abajo.

### 5. Inicializar la base de datos

```bash
python database/init_db.py
```

### 6. Correr el agente en local

```bash
python main_local.py
```

¡Listo! El bot va a enviarte un mensaje de confirmación por Telegram.

---

## Cómo obtener las credenciales de Meta

### Paso 1: Crear una aplicación en Meta Developers

1. Andá a https://developers.facebook.com/apps
2. Hacé clic en **"Crear app"**
3. Elegí el tipo **"Business"**
4. Poné un nombre (ej: "NEXA Ads Manager") y completá los datos
5. En el panel de tu app, copiá el **App ID** (número grande arriba a la izquierda)
6. Andá a **Configuración → Básica** y copiá el **App Secret** (hacé clic en "Mostrar")

### Paso 2: Obtener el Access Token

1. Andá a https://developers.facebook.com/tools/explorer
2. Seleccioná tu app en el menú superior derecho
3. Hacé clic en **"Generate Access Token"**
4. Seleccioná estos permisos:
   - ✅ `ads_management`
   - ✅ `ads_read`
   - ✅ `business_management`
5. Copiá el token generado (empieza con `EAA`)

> **Importante:** Para que el token dure más tiempo, convertilo a "Long-Lived Token" en https://developers.facebook.com/tools/debug/accesstoken

### Paso 3: Obtener el Ad Account ID

1. Andá a https://business.facebook.com/adsmanager
2. En la URL o en el selector de cuenta, vas a ver un número
3. Ese número es tu **Account ID** — el formato en `.env` es `act_XXXXXXXXXX`

---

## Cómo configurar el bot de Telegram

Si ya tenés un bot existente:
- Poné el token del bot en `TELEGRAM_BOT_TOKEN`
- Para obtener tu Chat ID: hablarle al bot y visitar `https://api.telegram.org/bot<TOKEN>/getUpdates`

Si necesitás crear un bot nuevo:
1. Buscá **@BotFather** en Telegram
2. Enviá `/newbot`
3. Seguí las instrucciones para elegir nombre y username
4. Copiá el token que te da

---

## Cómo correr en local

```bash
# Con DRY_RUN=true (recomendado para empezar — no toca las campañas reales)
DRY_RUN=true python main_local.py

# Cuando estés listo para modo real:
DRY_RUN=false python main_local.py
```

El bot va a enviarte un mensaje de confirmación y estar listo para recibir comandos.

---

## Cómo usar el bot

### Comandos disponibles

```
/start     → Iniciar configuración inicial
/estado    → Ver estado actual de todas las campañas
/reporte   → Reporte completo del día
/pausados  → Ver qué anuncios pausé y por qué
/config    → Ver y modificar los límites del agente
/test      → Probar el agente sin tocar campañas reales
/ayuda     → Ver todos los comandos
```

### Lenguaje natural (sin comandos)

También podés escribirle directamente:

- "¿Cómo vienen mis campañas?"
- "¿Cuánto gasté hoy?"
- "¿Por qué pausaste ese anuncio?"
- "¿Qué está andando mejor?"
- "Cambiar límite a 8"

---

## Ejemplos de interacción con el bot

### /estado
```
📊 Estado actual — 14:30 hs

💰 Gasto hoy: $4.50 / $10.00 USD
[▓▓▓▓░░░░░░] 45%

📋 Campañas:
  ✅ Activas: 2
  ⏸ Pausadas: 1
  📊 Total: 3
```

### Notificación automática de pausa
```
❌ Pausé un anuncio

📢 Anuncio: Campaña Verano — Descuento 30%

💡 ¿Por qué? Gastó $3.50 USD hoy pero casi nadie hizo clic
(CTR: 0.35%). No está funcionando.

📊 Detalle técnico: spend=$3.50 > $3, CTR=0.35% < 0.5%
```

### Reporte diario (8:00 AM)
```
📊 Reporte NEXA — 22/03/2026

💰 Gasto total del día: $6.20 USD
👁 Alcance total: 18,500 personas
🖱 Clics totales: 142
🎯 Conversiones: 4

---
📋 Estado de campañas:

✅ Promoción Verano — Activo
   💰 Gasto: $3.80 | 🖱 Clics: 95 | 📈 CTR: 2.50%

❌ Remarketing Agosto — Pausado por el agente
   📝 Razón: Gastó $2.40 sin generar ningún resultado

---
🤖 Acciones que tomé hoy:
- ❌ Pausé Remarketing Agosto: Gastó $2.40 sin resultados

💡 Mi recomendación de hoy:
Las creatividades del anuncio pausado pueden necesitar
un refresh. Probá con imágenes nuevas.
```

---

## Modificar los límites de configuración

Desde Telegram podés modificar los parámetros escribiendo:
- `cambiar límite a 8` → cambia el gasto máximo diario a $8 USD
- O usá el comando `/config` para ver la configuración actual

> **Nota:** El límite máximo no puede superar $10 USD en esta versión (es una medida de seguridad hardcodeada).

---

## Cómo hacer deploy en Railway (producción con URL pública)

Railway te da una URL pública para que el bot funcione con webhook en lugar de polling.

### Paso 1: Crear cuenta en Railway
Andá a https://railway.app y creá una cuenta gratis.

### Paso 2: Crear un nuevo proyecto
1. Hacé clic en **"New Project"**
2. Elegí **"Deploy from GitHub repo"**
3. Conectá tu cuenta de GitHub y seleccioná este repositorio

### Paso 3: Configurar las variables de entorno
En Railway, andá a tu servicio → **"Variables"** y agregá todas las variables del archivo `.env.example`.

Variables adicionales para Railway:
```env
ENVIRONMENT=production
WEBHOOK_URL=https://tu-app.up.railway.app  # Railway te da este URL
DATABASE_URL=postgresql://...              # Railway lo provee automáticamente con PostgreSQL plugin
```

### Paso 4: Deploy
Railway hace el deploy automáticamente cuando pusheás al repositorio. En unos minutos el agente está corriendo en la nube.

> **Tip:** Usá el plugin de PostgreSQL de Railway para la base de datos en producción. Railway configura `DATABASE_URL` automáticamente.

---

## Troubleshooting

### El bot no responde

1. Verificá que `TELEGRAM_BOT_TOKEN` es correcto
2. Verificá que `TELEGRAM_CHAT_ID` es tu chat ID (no el del bot)
3. Revisá los logs: `python main_local.py` muestra todo en tiempo real

### Error "Token de Meta inválido"

El token de Meta tiene una vida útil. Renovalo siguiendo el Paso 2 de "Cómo obtener credenciales de Meta".

### Error "No se pudo conectar a la base de datos"

En local, borrar el archivo `nexa_agent.db` y volver a ejecutar:
```bash
python database/init_db.py
```

### El agente pausa demasiados anuncios

Revisá el comando `/config` — quizás el límite de gasto está muy bajo. Podés cambiarlo con:
```
cambiar límite a 8
```

---

## Arquitectura del sistema

```
Usuario (Telegram)
       │
       ▼
 NexaBot + Handlers
       │
       ├──────────────────┐
       ▼                  ▼
MetaConnector       DecisionEngine
(API de Meta)     (Claude Opus 4.6)
       │                  │
       └─────────┬────────┘
                 ▼
          ActionExecutor
          (DRY_RUN / Real)
                 │
          ┌──────┴──────┐
          ▼             ▼
       Database    NexaBot
       (SQLite/    (notificaciones)
       PostgreSQL)
                 ▲
                 │
           AgentScheduler
           (ciclos automáticos)
```

---

## Cómo continuar el desarrollo

El proyecto tiene una arquitectura modular — cada componente es independiente:

- **Agregar nuevas reglas de pausa:** Modificar `agents/decision_engine.py` → `_aplicar_reglas_hardcodeadas()`
- **Agregar nuevos comandos al bot:** Agregar handlers en `telegram/handlers.py` y registrarlos en `NexaHandlers.registrar_handlers()`
- **Cambiar el modelo de IA:** Modificar `model="claude-opus-4-6"` en `agents/decision_engine.py`
- **Agregar nuevas tablas:** Definirlas en `database/models.py` y migrar con Alembic
- **Agregar métricas nuevas:** Extender `CAMPOS_INSIGHTS` en `agents/meta_connector.py`

---

## Seguridad

- ✅ Todas las credenciales en variables de entorno
- ✅ El bot solo responde al propietario (filtro por chat_id)
- ✅ Los logs no contienen tokens ni credenciales
- ✅ El límite de $10 USD es imposible de superar desde la configuración
- ✅ Modo DRY_RUN para testear sin riesgo
- ✅ Todas las acciones quedan registradas en la base de datos

---

## Licencia

Proyecto privado de NEXA Agency. Uso interno únicamente.
