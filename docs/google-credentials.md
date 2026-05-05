# Credenciales Google para Vimex

Vimex necesita dos tipos de credenciales distintas:

## 1. OAuth Client ID

Se usa para que los usuarios inicien sesion con su cuenta de Google Workspace.

Variables relacionadas:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI`

### Como obtenerlo

1. Entra a Google Cloud Console.
2. Crea o selecciona un proyecto.
3. Ve a `APIs & Services > OAuth consent screen`.
4. Configura la pantalla de consentimiento.
   - Tipo recomendado al inicio: `Internal` si solo lo usara tu organizacion de Workspace.
   - Agrega tu dominio si Google lo pide.
5. Ve a `APIs & Services > Credentials`.
6. Crea `OAuth client ID`.
7. Tipo de aplicacion: `Web application`.
8. Agrega estos orígenes autorizados:
   - `http://localhost:3000`
   - `http://127.0.0.1:3000`
9. Agrega este redirect URI autorizado:
   - `http://localhost:8000/auth/google/callback`
10. Guarda el `Client ID` y `Client Secret`.

## 2. Service Account

Se usa para que el backend pueda hablar con Google APIs de forma programatica.

Variables relacionadas:

- `GOOGLE_SERVICE_ACCOUNT_EMAIL`
- `GOOGLE_SERVICE_ACCOUNT_KEY_PATH`

### Como obtenerla

1. En Google Cloud Console ve a `IAM & Admin > Service Accounts`.
2. Crea una nueva service account para Vimex.
3. Asigna un nombre claro, por ejemplo `vimex-readonly`.
4. Crea una key de tipo JSON.
5. Descarga el archivo y guardalo fuera del repo o en una ruta local segura.
6. Usa esa ruta en `GOOGLE_SERVICE_ACCOUNT_KEY_PATH`.

### Importante

La service account no ve automaticamente tus Sheets de Drive.

Para que pueda leer un Google Sheet:

1. Abre el Sheet.
2. Haz clic en `Compartir`.
3. Comparte el archivo con el email de la service account.
4. Dale permisos de `Viewer`.

## APIs que debes habilitar

En `APIs & Services > Library` habilita:

- `Google Drive API`
- `Google Sheets API`

## Recomendacion para Vimex

Para la fase 1:

- Usa OAuth para autenticar usuarios reales del sistema.
- Usa service account para pruebas tecnicas controladas o para un conjunto de Sheets compartidos explicitamente.

Para produccion probablemente convendra que Django opere principalmente con el token OAuth del usuario autenticado, porque asi respetas mejor permisos reales y auditoria por persona.

## Valores que debes llenar en `.env`

```env
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback
GOOGLE_SERVICE_ACCOUNT_EMAIL=...
GOOGLE_SERVICE_ACCOUNT_KEY_PATH=/ruta/segura/service-account.json
```
