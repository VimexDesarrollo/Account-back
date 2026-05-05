# Vimex Backend — Reglas de implementación

Este documento define el estándar obligatorio para cualquier cambio en el backend de Vimex.

El backend de Vimex no es un accesorio del frontend. Es la capa crítica del sistema: autenticación, permisos, acceso a Google Workspace, auditoría, seguridad y lógica de negocio viven aquí. Por lo tanto, ningún cambio debe hacerse “rápido” a costa de dejar deuda técnica, riesgos de seguridad o comportamiento ambiguo.

## Principios base

1. No dejar deuda técnica evitable.
2. Toda funcionalidad nueva debe salir con tests.
3. Seguridad primero, conveniencia después.
4. Los permisos y roles nunca se asumen: se implementan y se prueban.
5. El frontend no resuelve lógica sensible; Django la centraliza.
6. Todo acceso a Google debe pasar por servicios controlados del backend.
7. Si una solución provisional genera fragilidad futura, se corrige antes de cerrar la tarea o se documenta explícitamente como deuda pendiente.

## Regla principal

No se considera terminada una tarea de backend si:

- no tiene tests adecuados,
- no respeta permisos/roles,
- no valida entradas,
- no contempla manejo de errores,
- o deja huecos básicos de seguridad.

## Testing obligatorio

Cada cambio de backend debe incluir los tests que correspondan.

Los tests no existen para “hacer que la app pase”. La app no define el nivel de exigencia del test; el test debe desafiar la implementación.

La filosofía correcta en Vimex es esta:

- Los tests deben ayudar a descubrir puntos vulnerables.
- Los tests deben revelar regresiones antes de producción.
- Los tests deben exponer huecos de permisos, validación y seguridad.
- Los tests deben detectar comportamientos que degraden la experiencia del usuario.
- Los tests no se escriben para cumplir un checklist ni para inflar cobertura artificial.

Si una prueba solo verifica el camino feliz y no ayuda a encontrar debilidades reales, entonces probablemente está incompleta.

### Mínimos esperados

- Tests de modelos cuando cambie lógica de datos.
- Tests de serializers para validación.
- Tests de endpoints para status codes, payloads y permisos.
- Tests de servicios para lógica de negocio.
- Tests de permisos por rol (`superadmin`, `admin`, `contadora`).
- Tests de casos negativos, no solo happy path.

### Reglas de testing

- No agregar endpoints sin pruebas.
- No agregar permisos sin probar accesos permitidos y denegados.
- Toda integración con Google debe probarse con mocks/fakes, no pegándose a Google real en tests automatizados.
- Los tests deben ser claros, pequeños y orientados a comportamiento.
- Si aparece un bug, primero se agrega o ajusta un test que lo capture.
- Los tests deben intentar romper supuestos incorrectos de la implementación.
- Los tests deben cubrir abuso, errores del usuario, inputs inválidos y estados inesperados.
- Los tests deben servir para encontrar fallas de seguridad y fricciones de uso, no solo para validar que “todo funciona”.
- No se aceptan tests escritos únicamente para satisfacer cobertura o para confirmar el caso ideal.

## Seguridad mínima obligatoria

Todo endpoint debe evaluarse bajo estas reglas:

- Autenticación explícita.
- Autorización explícita.
- Validación de inputs.
- Respuestas seguras sin filtrar secretos.
- Manejo correcto de errores.
- Logging o auditoría cuando aplique.

### Controles base obligatorios

- `IsAuthenticated` por defecto en DRF, salvo endpoints públicos justificados.
- Permisos por rol en vistas administrativas o de historial global.
- Rate limiting para endpoints sensibles:
  - login
  - callback OAuth
  - refresh token
  - búsqueda
  - historial
- JWT con expiraciones razonables.
- CORS restringido a orígenes conocidos.
- `ALLOWED_HOSTS` explícito por entorno.
- Secretos únicamente vía variables de entorno.
- Nunca hardcodear tokens, keys ni credenciales.
- Usuarios desactivados no pueden autenticarse aunque Google valide la cuenta.
- Todo acceso o búsqueda sensible debe ser auditable.

## Manejo de deuda técnica

La deuda técnica no se “esconde” dentro de una implementación.

### Reglas

- No duplicar lógica si puede abstraerse limpiamente.
- No dejar `TODO` ambiguos.
- No introducir código muerto.
- No dejar ramas sin usar “por si luego sirven”.
- No mezclar lógica de negocio con vistas si debe vivir en servicios.
- No mezclar configuración sensible con código.
- Si una limitación externa obliga una solución temporal, debe documentarse de forma explícita con impacto y siguiente paso recomendado.

## Arquitectura esperada

El backend Django actúa como intermediario entre Google y el frontend.

### Por lo tanto

- Next.js no habla directo con Google.
- Los tokens de Google se manejan en backend.
- La lectura de Drive/Sheets se encapsula en servicios del backend.
- El frontend recibe JSON procesado, no respuestas crudas de Google.
- La lógica de permisos, auditoría, búsqueda e historial pertenece al backend.

## Buenas prácticas de implementación

- Usar serializers para validar entrada y salida cuando corresponda.
- Mantener vistas delgadas y servicios claros.
- Mantener nombres descriptivos y consistentes.
- Preferir código explícito sobre “magia”.
- Escribir comentarios solo cuando agreguen contexto real.
- Centralizar constantes y configuración sensible.
- Diseñar pensando en trazabilidad y mantenibilidad.

## Reglas para integraciones con Google

- El acceso a Google debe estar encapsulado en módulos/servicios dedicados.
- No dispersar llamadas a Google por múltiples vistas.
- Definir claramente qué credencial usa cada flujo:
  - OAuth client para autenticación de usuarios
  - service account o token delegado para acceso programático, según el caso
- Todo error de Google debe convertirse en errores controlados del backend.
- No exponer payloads internos completos de Google al frontend.

## Roles y permisos

Los roles del sistema son:

- `superadmin`
- `admin`
- `contadora`

### Reglas mínimas

- `superadmin` puede administrar usuarios.
- `admin` puede ver historial global según reglas del sistema.
- `contadora` solo puede ver su propia información e historial.
- Cualquier cambio de permisos debe incluir tests de acceso permitido y denegado.

## Definición de terminado para backend

Una tarea de backend está terminada solo si:

1. El código corre.
2. Los tests pasan.
3. Los permisos están implementados.
4. Las validaciones están cubiertas.
5. No deja deuda técnica importante sin documentar.
6. La seguridad básica quedó contemplada.
7. El cambio es entendible y mantenible para el siguiente paso del proyecto.
