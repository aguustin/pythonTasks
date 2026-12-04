# Velatrix — Gestor de tareas para equipos

Gestor de tareas estilo Kanban para empresas, comercios, kioscos y equipos de trabajo.
Multi-organización, con permisos por tablero, columnas personalizables, responsables,
prioridades, comentarios e historial de actividad.

> **Estado:** MVP completo (backend + frontend), listo para pruebas con usuarios reales. Para lanzarlo
> comercialmente faltan la API key de Resend y el dominio verificado para los correos (D25).

**Velatrix One · Projects** — *Gestión de proyectos y equipos.* Lo que incluye el MVP:

- Cuentas con sesión segura, recuperación de contraseña y cierre de sesiones.
- Organizaciones, integrantes con roles e invitaciones por link (con correo opcional).
- Proyectos con acceso por organización o restringido, favoritos, archivado y configuración.
- Tablero con columnas propias (hasta 6), alta rápida, arrastrar y soltar, "Mover a…", filtros y
  "Solo mis tareas"; detalle de la tarea con responsables, prioridad, vencimiento, comentarios e historial.
- **Mis tareas** e **Inicio** con los mismos criterios (Vencidas · Hoy · Esta semana · Más adelante · Sin fecha),
  marcar como hecha con "Deshacer", resumen de proyectos y carga por integrante.
- Tema claro y oscuro, celular con barra inferior, atajos de teclado y accesibilidad WCAG 2.2 AA.

---

## Stack

**Backend:** Python 3.12 · Django 5.2 LTS · Django REST Framework · SimpleJWT (con blacklist) ·
PostgreSQL (SQLite en local) · Cloudinary (opcional) · Gunicorn + WhiteNoise · Docker

**Frontend:** Next.js 16 (App Router, TypeScript) · React 19 · Tailwind CSS 4 · Lucide · BFF con sesión en
cookie httpOnly cifrada (ver [`taskfront/README.md`](taskfront/README.md))

---

## Conceptos y permisos

```
Usuario ──< Membresía >── Organización ──< Tablero ──< Columna (máx. 6) ──< Tarea ──< Comentario
                 (dueño/admin/miembro)        │                                  │
                                              └──< Miembro del tablero           └── Responsables (varios)
                                                   (admin/editor/lector)
```

- Un usuario puede pertenecer a **varias organizaciones**.
- **Rol en la organización:** `owner` (dueño), `admin`, `member`, `guest` (invitado: persona externa que solo ve
  los proyectos que le comparten, directo o por un equipo; no ve los abiertos a la organización, no crea proyectos
  ni ve la lista de integrantes ni los equipos).
- **Quién crea proyectos (D4):** `organization.project_creation` = `members` (por defecto: cualquiera salvo
  invitados) o `managers` (solo dueño y admins). Aplica también a duplicar. Lo cambian dueño y admins.
- **Equipos:** grupos de integrantes de la organización (los gestionan dueño y admins) que se pueden sumar a un
  proyecto con un permiso.
  - Dueño y admins: son admin de todos los tableros, invitan y gestionan miembros.
  - Los admins solo gestionan miembros comunes; solo un dueño nombra o quita dueños.
  - Siempre tiene que quedar al menos un dueño.
- **Permiso en el tablero** (efectivo):
  1. Dueño/admin de la organización → `admin`.
  2. Si no, el **más alto** entre: el permiso directo en el tablero, el de sus equipos con acceso y, si el tablero
     tiene `visibility=organization` y no es invitado, el `organization_role` del tablero.
  3. Ninguno → sin acceso (la API responde 404, no revela que existe).
  Si alguien pierde el acceso (sale de un equipo, se borra el equipo, se quita el equipo del proyecto, pasa a
  invitado), deja de ser responsable de esas tareas (regla D18).

| Acción | lector | editor | admin |
|---|:-:|:-:|:-:|
| Ver tablero, tareas, actividad | ✓ | ✓ | ✓ |
| Comentar | ✓ | ✓ | ✓ |
| Mover tareas **asignadas a uno mismo** | ✓ | ✓ | ✓ |
| Crear / editar / mover / borrar cualquier tarea | | ✓ | ✓ |
| Editar / borrar tablero, columnas y miembros | | | ✓ |

- Cada tablero nace con 3 columnas (`Pendiente`, `En curso`, `Hecho`) y admite **hasta 6**.
  Las columnas con `is_done=true` marcan las tareas como completadas (`completed_at`).
- Invitaciones por **link** de un solo uso, vencen a los 7 días. Pueden atarse a un email.

---

**Subtareas:** una tarea puede tener subtareas (un solo nivel). Son tareas completas (responsables, fechas, estado,
comentarios), pero no son tarjetas del tablero: se ven dentro de su madre. Su `position` es el orden dentro de la madre
y moverlas solo cambia su estado. Cuentan en Mis tareas, Inicio, búsqueda y reportes; el avance del proyecto cuenta
solo las tarjetas. Borrar la madre borra sus subtareas; duplicar un proyecto con tareas copia las subtareas abiertas.

**Campos personalizados y cronograma:** cada proyecto define hasta 10 campos (texto, número, fecha, lista, casilla);
los valores viven en `Task.custom` y la API los valida según el tipo. Las dependencias («bloqueada por») son entre
tarjetas del mismo proyecto y nunca forman ciclos; la vista Cronograma las dibuja como flechas.

**Automatizaciones:** reglas por proyecto «cuando se crea una tarea / cuando pasa a la columna X → avisar, asignar,
cambiar prioridad, agregar etiqueta o poner vencimiento a N días». Corren dentro de la operación que las dispara, a
nombre de quien la hizo (la actividad las marca como automáticas). Ninguna acción mueve tareas: no hay cadenas ni
bucles. Asignar se saltea si la persona ya no tiene acceso (D18).

**Auditoría y retención:** `AuditEvent` registra (con IP y copia de los nombres) los cambios de integrantes,
invitaciones, equipos, configuración y proyectos —incluido borrarlos—; lo ven dueño y admins. `retention_days`
(90/180/365/730 o sin límite; lo cambia solo un dueño) borra la actividad, la auditoría y los avisos más viejos: al
cambiarla, al abrir la auditoría y con `python manage.py purge_retention` (para correr a diario con cron).

**Integraciones:** calendario personal suscribible (iCal, enlace secreto regenerable) y webhooks salientes por
organización (eventos de tareas y comentarios, firmados con HMAC-SHA256 en `X-Velatrix-Signature`, enviados en segundo
plano, sin redirecciones, solo a direcciones https públicas —se verifica al guardar y al enviar— y pausados solos tras
10 fallas seguidas). El email entrante queda pendiente (necesita un proveedor de correo).

**Adjuntos:** privados. Se guardan con nombre al azar (Cloudinary *raw* si está configurado; si no, `MEDIA_ROOT`) y solo
se descargan pasando por la API, que verifica el acceso en cada pedido. El tipo se decide por el contenido del archivo,
no por la extensión (sin SVG ni HTML). Al borrar el adjunto, la tarea o el proyecto, se borra el archivo.

## API v1

Base: `/api/v1/` · Autenticación: `Authorization: Bearer <access>` · Errores en español.

### Autenticación
| Método | Ruta | Descripción |
|---|---|---|
| POST | `auth/register/` | `{email, full_name, password, password_confirm}` → `{user, tokens}` |
| POST | `auth/login/` | `{email, password}` → `{user, tokens}` |
| POST | `auth/refresh/` | `{refresh}` → `{access, refresh}` (rota el refresh) |
| POST | `auth/logout/` | `{refresh}` → cierra esta sesión |
| POST | `auth/logout-all/` | Cierra todas las sesiones del usuario (access incluidos, al instante) |
| GET/PATCH | `auth/me/` | Perfil (`full_name` editable) |
| POST | `auth/change-password/` | `{current_password, new_password}` → `{tokens}` nuevos; cierra las demás sesiones y avisa por correo |
| POST | `auth/password-reset/` | `{email}` → 202, siempre la misma respuesta. Envía el enlace si la cuenta existe |
| POST | `auth/password-reset/confirm/` | `{token, new_password, new_password_confirm}`. Un solo uso, vence a los 60 min; cierra todas las sesiones |

**Sesiones:** access de 10 minutos; refresh rotativo que vence tras 7 días sin uso; límite absoluto de 30 días
desde el login. Cada token lleva la versión de sesión del usuario (`sv`): cerrar todas las sesiones o cambiar
la contraseña la incrementa e invalida al instante todo lo emitido antes. El frontend guarda los tokens en el
servidor de Next.js (BFF) dentro de una cookie httpOnly; el navegador nunca los ve (ver
`docs/especificacion-funcional.md` §9 bis).

### Organizaciones
| Método | Ruta | Permiso |
|---|---|---|
| GET/POST | `organizations/` | Mis organizaciones / crear (quedo como dueño) |
| GET/PATCH/DELETE | `organizations/{id}/` | miembro / admin / dueño · PATCH `{name?, project_creation?}` |
| POST | `organizations/{id}/leave/` | miembro |
| GET | `organizations/{id}/members/` | miembro |
| PATCH/DELETE | `organizations/{id}/members/{membership_id}/` | admin (ver reglas) |
| GET | `organizations/{id}/members/{membership_id}/impact/?role=…` o `?remove=true` | admin · vista previa: tareas que la persona dejaría de tener asignadas |
| GET/POST | `organizations/{id}/invitations/` | admin · `{email?, role}` · `?status=pending`. Con email, se envía por correo (`email_sent`) |
| GET/POST | `organizations/{id}/teams/` | integrante (no invitado) / admin · `{name}` → incluye `members` y `projects` |
| PATCH/DELETE | `organizations/{id}/teams/{team_id}/` | admin |
| POST · DELETE | `organizations/{id}/teams/{team_id}/members/` `{user_id}` · `…/members/{user_id}/` | admin |
| GET | `organizations/{id}/home/` | miembro · panel de Inicio: mis contadores, próximas tareas y (propietario/admin/líder) resumen de proyectos y carga por persona |
| GET | `organizations/{id}/reports/?weeks=4\|8\|12\|26&board=` | miembro · completadas y creadas por semana; totales, `projects` y `people` con abiertas, vencidas, resolución (días de creación a terminada: `median_days`, `p85_days`) y `on_time_rate`; solo proyectos que ve |
| GET | `organizations/{id}/reports/completed/?weeks=&board=` | miembro · detalle de completadas del período (para exportar a CSV; máx. 5000) |
| GET | `organizations/{id}/workload/?board=&team=[&person=]` | miembro · carga del equipo: tareas abiertas por persona y vencimiento (vencidas, esta semana, próxima, más adelante, sin fecha) en proyectos activos que ve; con `person` (0 = sin responsable), sus tareas (máx. 200) |
| GET | `organizations/{id}/audit/?category=org\|member\|invitation\|team\|project&actor=&q=` | admin · auditoría (paginada); aplica la retención antes de listar |
| GET/POST · DELETE | `me/calendar/` | yo · mi enlace de calendario iCal (POST lo regenera, DELETE lo desactiva) |
| GET | `calendar/{token}.ics` | sin sesión (enlace secreto) · mis tareas abiertas con vencimiento; el frontend lo publica en `/ical/{token}.ics` |
| GET/POST | `organizations/{id}/webhooks/` | admin · `{url, events[], board?}`; el `secret` se devuelve solo al crear |
| PATCH/DELETE | `organizations/{id}/webhooks/{id}/` | admin · `{enabled, events, url}` |
| POST | `organizations/{id}/webhooks/{id}/test/` | admin · envío de prueba (`ping`) |
| GET | `organizations/{id}/activity/?board=&actor=` | miembro · actividad de los proyectos que ve (paginada; filtros por proyecto y persona) |
| DELETE | `organizations/{id}/invitations/{inv_id}/` | admin (revoca) |
| GET | `invitations/{token}/` | **público** — datos para mostrar la invitación |
| POST | `invitations/{token}/` | usuario logueado — aceptar |

El link de invitación es `{FRONTEND_URL}/invitacion/{token}`.

### Tableros, columnas y tareas
| Método | Ruta | Permiso |
|---|---|---|
| GET | `boards/?organization={id}[&archived=true]` | proyectos visibles, sin archivados por defecto. Incluye `my_role`, `is_favorite`, `tasks_total`, `tasks_done`, `tasks_overdue` y `leads` (líderes explícitos) |
| POST | `boards/` | miembro de la org · JSON o multipart (`image`) |
| GET | `boards/{id}/` | lector (incluye `columns`) |
| PATCH/DELETE | `boards/{id}/` | admin. `status` (`active`/`on_hold`/`completed`), `start_date`, `due_date`. Archivado = solo lectura |
| POST | `boards/{id}/archive/` · `boards/{id}/restore/` | admin |
| POST | `boards/{id}/duplicate/` | lector e integrante de la org · `{title, include_tasks?, include_members?, keep_dates?}` → `{id}`. Plantillas: copia columnas y acceso; tareas abiertas opcionales; miembros solo si duplica un líder; responsables sin acceso se omiten |
| POST/DELETE | `boards/{id}/favorite/` | lector · favorito personal |
| POST | `boards/{id}/access-preview/` | admin · `{visibility?, remove_user_ids?}` → responsables que perderían el acceso (no cambia nada) |
| GET/POST | `boards/{id}/members/` | lector / admin · `{user_id, role}` |
| PATCH/DELETE | `boards/{id}/members/{member_id}/` | admin |
| GET/POST | `boards/{id}/columns/` | lector / admin (máx. 6) |
| PATCH | `boards/{id}/columns/{col_id}/` | admin · `{name, color, is_done}` |
| DELETE | `boards/{id}/columns/{col_id}/?move_to={col_id}` | admin (`move_to` obligatorio si tiene tareas) |
| POST | `boards/{id}/columns/reorder/` | admin · `{order: [ids]}` |
| GET/POST | `boards/{id}/teams/` | lector / admin · `{team_id, role}` (equipo de la misma organización) |
| PATCH/DELETE | `boards/{id}/teams/{access_id}/` | admin · `{role}` |
| GET/POST | `boards/{id}/labels/` | lector / editor · `{name, color}` (`gray`/`red`/`orange`/`yellow`/`green`/`teal`/`blue`/`purple`), nombre único por proyecto |
| PATCH/DELETE | `boards/{id}/labels/{label_id}/` | admin |
| GET/POST | `boards/{id}/categories/` | lector / líder · `{name, color}` (hasta 12; una por tarea con `category` en la tarea) |
| PATCH/DELETE | `boards/{id}/categories/{cat_id}/` | líder · borrar deja las tareas sin categoría |
| GET/POST | `boards/{id}/fields/` | lector / líder · `{name, kind: text\|number\|date\|select\|checkbox, options?: [{label}]}` (hasta 10 por proyecto) |
| PATCH/DELETE | `boards/{id}/fields/{field_id}/` | líder · `{name?, options?}` (el tipo no cambia). Borrar un campo u opción borra esos valores |
| GET/POST | `boards/{id}/automations/` | lector / líder · `{trigger: task_created\|task_moved, column?, action: notify\|assign\|set_priority\|add_label\|set_due, audience?, user?, label?, priority?, days?}` (hasta 20) |
| PATCH/DELETE | `boards/{id}/automations/{rule_id}/` | líder · solo `{enabled}` (para cambiar una regla se borra y se crea otra) |
| POST | `tasks/{id}/dependencies/` | editor · `{blocked_by: id}` (misma tarjeta del proyecto, sin ciclos) |
| DELETE | `tasks/{id}/dependencies/{blocker_id}/` | editor |
| POST | `tasks/{id}/subtasks/` | editor · `{title}` → subtarea (un solo nivel) al final de la madre, en la primera columna sin terminar |
| POST | `boards/{id}/import/` | editor · `multipart` con `file` (.xlsx o CSV, hasta 5 MB y 1000 filas), `mapping` (JSON `{campo: índice de columna}`, opcional) y `commit=1` para crear; sin `commit`, vista previa con correspondencia sugerida y avisos por fila. Todo o nada; no dispara avisos ni automatizaciones |
| GET/POST | `tasks/{id}/attachments/` | lector / editor o responsable · `multipart` con `file` (hasta `MAX_UPLOAD_ATTACHMENT_MB`, 20 por tarea; fotos, PDF, Office, texto, CSV) |
| GET | `attachments/{id}/download/?inline=1` | lector · el frontend lo publica en `/adjuntos/{id}` (nunca se expone la URL del almacenamiento; sin caché) |
| DELETE | `attachments/{id}/` | quien lo subió o editor · borra también el archivo |
| GET/POST | `tasks/{id}/checklist/` | lector / editor · `{text}` |
| PATCH/DELETE | `checklist/{id}/` | editor (un lector responsable puede cambiar solo `done`) / editor |
| GET/POST | `boards/{id}/tasks/` | lector / editor |
| GET | `boards/{id}/activity/[?task={id}]` | lector (paginado) |
| GET/PATCH/DELETE | `tasks/{id}/` | lector / editor / editor |
| POST | `tasks/{id}/move/` | editor, o lector asignado · `{column, position?}` |
| POST | `tasks/{id}/complete/` | editor, o lector asignado · a la primera columna de terminadas. Devuelve `previous: {column, position}` para deshacer con `move/` |
| POST | `tasks/{id}/reopen/` | editor, o lector asignado · a la primera columna sin terminar, al final |
| GET/POST/DELETE | `tasks/{id}/follow/` | lector · seguir la tarea → `{following}`. Quien la sigue recibe sus comentarios y cuando se termina |
| GET | `boards/{id}/people/` | lector · personas con acceso al proyecto y su permiso efectivo (para elegir responsables) |
| GET/POST | `tasks/{id}/comments/` | lector |
| PATCH/DELETE | `comments/{id}/` | autor / autor o admin. Comentarios: `{text, mention_ids?}`; solo cuentan las personas con acceso cuyo `@Nombre` está en el texto |
| GET | `notifications/?organization={id}[&unread=true]` | mis avisos (paginado) en proyectos que hoy puedo ver |
| GET | `notifications/unread-count/?organization={id}` | `{count}` |
| POST | `notifications/{id}/read/` · `notifications/read-all/?organization={id}` | marcar como leídos |
| GET/POST/DELETE | `notifications/push/[?endpoint=]` | avisos push en este dispositivo: `{enabled, public_key, mine}` · activar `{endpoint, keys: {p256dh, auth}}` (solo servicios push conocidos, por HTTPS) · desactivar `{endpoint}` |
| GET | `search/?organization={id}&q=texto` | miembro · búsqueda global (mín. 2 letras): proyectos (5) y tareas (12) de proyectos visibles y no archivados; tareas abiertas primero |
| GET | `my-tasks/` | mis tareas asignadas, en todas mis organizaciones (incluye `board_title`, `board_color`, `column_name`, `is_done`) |

**Regla de responsables:** todo responsable tiene acceso al proyecto. Si alguien pierde el acceso (sale del
proyecto, el proyecto pasa a privado, baja de rol en la organización), deja de ser responsable de esas tareas y
queda registrado en la actividad (`assignees_removed`). Las vistas previas sirven para avisar antes de confirmar.

**Tarea:** `title`, `description`, `priority` (`low`/`medium`/`high`/`urgent`), `start_date` (opcional, no posterior
al vencimiento), `due_date`,
`column`, `assignee_ids` (escritura) / `assignees` (lectura), `label_ids` / `labels` (del mismo proyecto),
`checklist_total` y `checklist_done` (lectura), `parent`, `subtasks_total` y `subtasks_done` (lectura), `custom` ({id del campo: valor}; al escribir se mezcla y `null` borra), `blocked_by` (ids, lectura), `repeat` (`none`/`daily`/`weekdays`/`weekly`/`monthly`).
Para cambiar de columna se usa `move/`.

**Recurrencia:** al pasar a una columna de terminadas, una tarea que se repite crea la próxima (misma información y
responsables) en la primera columna sin terminar, con la siguiente fecha posterior a hoy. Se crea una sola vez por
tarea, aunque se reabra y se vuelva a terminar. Sin tareas programadas en el servidor.

**Filtros** (`boards/{id}/tasks/` y `my-tasks/`): `assignee=<id>|me|none`, `priority=high,urgent`,
`due=overdue|today|week|none`, `status=open|done|all`, `column=<id>`, `q=texto`.
En `my-tasks/` además `organization=<id>` y, dentro de ella, `team=<id>`; por defecto `status=open`.
`organizations/{id}/home/` y `organizations/{id}/activity/` también aceptan `team=<id>`: solo cuentan los
proyectos a los que ese equipo tiene acceso (los invitados reciben 403; un equipo de otra organización, 400).

**Avisos (notificaciones):** te asignaron · comentaron en una tarea tuya o que seguís · te mencionaron · se terminó
una tarea tuya o que seguís · vence mañana. Nunca se avisa a quien hizo la acción ni a quien no tiene acceso al
proyecto; la mención reemplaza al aviso de comentario. "Vence mañana" se genera al consultar los avisos (una vez por
tarea y día), sin tareas programadas.

**Inicio y Mis tareas usan los mismos grupos:** vencidas (antes de hoy) · hoy · esta semana (de mañana a 7 días)
· más adelante · sin fecha; solo tareas abiertas de proyectos no archivados. Los contadores de
`organizations/{id}/home/` (`overdue`, `today`, `week`) cuentan exactamente esos grupos.

Otros: `GET /health/` (chequeo de vida) · `/admin/` (panel de Django).

---

## Desarrollo local

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

pip install -r requirements.txt
cp .env.example .env            # y poner DEBUG=True para usar SQLite
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Tests: `python manage.py test tests`

Con Docker (backend + PostgreSQL): `docker compose -f Docker-compose.yml up --build`

Frontend: `cd taskfront && cp .env.example .env.local && npm install && npm run dev` (ver [`taskfront/README.md`](taskfront/README.md)).

---

## Variables de entorno

Ver [`.env.example`](.env.example). En producción son obligatorias `SECRET_KEY`, `ALLOWED_HOSTS`,
`DATABASE_URL`, `FRONTEND_URL`, `BFF_SHARED_SECRET`, `RESEND_API_KEY` y `EMAIL_FROM` (con dominio verificado
en Resend). Sin `SECRET_KEY` la app no arranca. `CORS_ALLOWED_ORIGINS` queda vacío: con el BFF el navegador no
llama a la API.
Si no se configura Cloudinary (`CLOUD_NAME`, `CLOUD_API_KEY`, `CLOUD_API_SECRET`) las imágenes
se guardan en disco.
Planes y cobro: los límites de cada plan están en `workspaces/plans.py` (Gratis por defecto; se cambia a mano en el
admin o pagando). El cobro usa suscripciones de Mercado Pago: cargar `MP_ACCESS_TOKEN` (las de "Credenciales de prueba" para
el sandbox), `MP_WEBHOOK_SECRET` y `BILLING_USD_ARS` (cotización para pasar los precios en dólares a pesos), y en el
panel de Mercado Pago apuntar el webhook (eventos de suscripciones) a `<API>/api/v1/billing/mercadopago/webhook/`.
Sin token, el pago desde la app queda desactivado.
Al cambiar `BILLING_USD_ARS`, `python manage.py actualizar_precios` muestra cuánto cambiaría cada suscripción activa y
`--aplicar` lo programa: los aumentos se avisan por email y rigen a los `BILLING_PRICE_NOTICE_DAYS` (30) días; las bajas,
en el momento. El cron diario cambia el monto en Mercado Pago cuando llega la fecha.
Las organizaciones nuevas tienen `TRIAL_DAYS` (30) de prueba del plan Equipo y después pasan a Gratis. Si vence un
pago hay 7 días de gracia y después la organización queda en solo lectura hasta pagar (o pasar a Gratis); si se
cancela, el plan sigue hasta el fin de lo pagado y pasa a Gratis. Nunca se borran datos. Los avisos por email a los
propietarios los manda `python manage.py revisar_cobros` (cron, una vez por día).

Avisos por email: "te asignó" y "te mencionó" salen en el momento; el resumen diario lo manda
`python manage.py enviar_resumen_diario` (cron, una vez por día, p. ej. 8:00). Cada persona los apaga en su perfil.
Correo: `RESEND_API_KEY`, o cualquier SMTP con `EMAIL_HOST`/`EMAIL_PORT`/`EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD`;
sin ninguno, los correos se escriben en la consola.

Avisos push: generar las claves una vez con `python manage.py generar_claves_push` y cargar
`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_SUBJECT`. Sin claves, la app funciona igual pero sin push.
Si se cambian las claves, cada dispositivo tiene que volver a activar los avisos.

## Despliegue

- **Backend:** imagen Docker (gunicorn, aplica migraciones al iniciar). Pensado para Render
  con PostgreSQL administrado. Respeta `PORT` y `WEB_CONCURRENCY`.
- **Frontend:** Vercel o Docker (`taskfront/Dockerfile`), con `API_URL`, `SESSION_SECRET` y `BFF_SHARED_SECRET`.
  El navegador nunca llama a la API directamente.
- **Tareas diarias:** un Cron Job de Render con la misma imagen del backend y las mismas variables de entorno,
  comando `python manage.py tareas_diarias`, horario `0 11 * * *` (8:00 de Argentina). Corre la retención de datos,
  los avisos de cobro (`revisar_cobros`) y el resumen diario por email (`enviar_resumen_diario`); si una falla, las
  demás corren igual y el job queda marcado con error.
