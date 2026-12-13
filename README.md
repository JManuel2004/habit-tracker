# Hábitos · Control de hábitos

Aplicación web para registrar hábitos **buenos** (los que quieres construir) y **malos** (los que quieres dejar), y marcar cada día cómo te fue:

- Hábito bueno: **Hecho** / **No hecho**.
- Hábito malo: **No caí** / **Caí**.

Incluye rachas (actual y mejor), historial de los últimos 30 días editable con un toque, resumen del día, edición, archivo y eliminación de hábitos, y cuentas de usuario para que cada persona vea solo sus hábitos. La interfaz está en español, es responsive (móvil y escritorio) y tiene modo oscuro automático.

![Panel de hoy](docs/screenshots/02-dashboard.png)

| Historial de 30 días | Nuevo hábito | Móvil |
|---|---|---|
| ![Detalle](docs/screenshots/04-detalle-historial.png) | ![Formulario](docs/screenshots/05-nuevo-habito.png) | ![Móvil](docs/screenshots/06-movil-hoy.png) |

## Stack

- Python 3.12+ / **Django 5.2**
- **PostgreSQL** en producción (vía `DATABASE_URL` y dj-database-url); SQLite automático en local
- gunicorn + WhiteNoise para estáticos
- CSS propio (sin frameworks ni CDN de JavaScript) y un JS mínimo con `fetch` para marcar sin recargar la página
- Zona horaria `America/Bogota`: “hoy” siempre corresponde al día en Colombia

## Cómo funciona

| Modelo | Campos principales |
|---|---|
| `Habit` | usuario, nombre, descripción, tipo (`good`/`bad`), ícono, color, archivado |
| `HabitLog` | hábito, fecha, `done` (único por hábito y día) |

`done = True` significa *lo hice* en un hábito bueno y *caí* en uno malo. Un día es “en verde” cuando se hizo el bueno o **no** se cayó en el malo. La racha actual cuenta los días en verde consecutivos hasta hoy; si hoy todavía no se ha marcado, se cuenta hasta ayer.

## Desarrollo local

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venvScriptsactivate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # opcional, para /admin
python manage.py runserver
```

Abre http://127.0.0.1:8000, crea una cuenta y registra tu primer hábito.

### Pruebas

```bash
python manage.py test
```

Cubren la lógica de rachas, los modelos, el aislamiento entre usuarios, el registro de cuenta y todas las vistas (crear, marcar, ciclar días pasados, editar, archivar, eliminar).

## Variables de entorno

| Variable | Producción | Descripción |
|---|---|---|
| `DATABASE_URL` | sí | Cadena de conexión de PostgreSQL |
| `SECRET_KEY` | sí | Clave secreta de Django (larga y aleatoria) |
| `DEBUG` | sí | `False` en producción |
| `ALLOWED_HOSTS` | opcional | Hosts separados por coma (en Render se agrega solo `RENDER_EXTERNAL_HOSTNAME`) |
| `CSRF_TRUSTED_ORIGINS` | opcional | Orígenes con esquema, p. ej. `https://mi-app.onrender.com` |

## Despliegue en Render

1. Crear una base de datos **PostgreSQL** y copiar su *Internal Database URL*.
2. Crear un **Web Service** desde este repositorio (rama `main`, runtime Python):
   - Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   - Start command: `gunicorn config.wsgi:application`
   - Health check: `/salud/`
3. Definir `DATABASE_URL`, `SECRET_KEY` y `DEBUG=False`.

El archivo `render.yaml` describe la misma configuración como Blueprint.

> En el plan gratuito de Render el servicio web se duerme tras ~15 minutos sin tráfico (la primera visita tarda ~1 minuto en despertar) y la base de datos gratuita vence a los 30 días.

## Estructura

```
config/              # settings, urls, wsgi
habits/              # modelos, vistas, servicios (rachas), formularios, pruebas
templates/           # base, panel, detalle, formularios, autenticación
static/css/app.css   # diseño completo
static/js/app.js     # marcado instantáneo con fetch
```
