# Rutigol · tus hábitos, tu carrera de futbolista

**Rutigol** = *rutina* + *gol*. Cada persona crea un futbolista (diseño original, sin clubes, jugadores ni marcas reales) y sus hábitos lo entrenan: los buenos suben sus atributos y los malos se los bajan. La idea es que mejorar tu rutina se vea como una carrera deportiva, con reglas **justas e iguales para todos**.

En vivo: https://habit-tracker-jaz7.onrender.com · Reglas completas en la app: **/reglamento/**

| Jornada | Mi jugador | Móvil |
|---|---|---|
| ![Jornada](docs/screenshots/02-jornada-dashboard.png) | ![Jugador](docs/screenshots/04-jugador-carta.png) | ![Móvil](docs/screenshots/09-movil-jornada.png) |
| ![Crear jugador](docs/screenshots/12-crear-jugador.png) | ![Reglamento](docs/screenshots/06-reglamento.png) | ![Modo oscuro](docs/screenshots/11-modo-oscuro.png) |

## Qué incluye

- **Carta de jugador** con nombre, dorsal, posición (POR, DEF, MED, DEL), nacionalidad, pierna hábil, camiseta personalizable (12 colores y 5 diseños) y nivel: bronce, plata, oro o élite.
- **Siete atributos**: Ritmo, Tiro, Pase, Regate, Defensa, Físico y Mentalidad. Cada hábito se vincula a uno o dos atributos y tiene una dificultad.
- **Jornada diaria**: hábitos buenos (*Entrenamientos*: Hecho / No hecho) y malos (*Rivales*: No caí / Caí). Ves al instante cuánto subió cada atributo, con animación y avisos.
- **Resultado del día**: victoria, empate o derrota según el rendimiento. También incluye forma de los últimos 7 días, racha de victorias, gráfica de evolución de la media, radar de atributos e insignias.
- **Ranking opcional** por forma semanal. No compara totales.
- **Reglamento** público con todas las fórmulas y números.
- Rachas e historial de 30 días por hábito (lo de antes sigue funcionando), modo claro y oscuro, y diseño adaptado a móvil con barra inferior.

## Mecánica (resumen del Reglamento)

Todos empiezan con **50 en cada atributo**. El techo es 99 y el piso es 40.

**XP de hábitos buenos por día**

```
XP del día = 10 × min(1, peso total / 4) × (peso cumplido / peso total) × (1 + bono de racha)
peso: fácil = 1, media = 1,5, difícil = 2
```

- **Presupuesto fijo** de 10 XP. Se alcanza completo con un peso de 4, por ejemplo dos hábitos difíciles. Tener 12 hábitos no da más XP que tener 3: solo cambia qué porcentaje cumples.
- El XP se reparte entre los atributos del hábito: 60/40 si tiene dos, o 100 % si tiene uno.
- **Tope de 6 XP por atributo y día**: concentrar todo en un solo atributo desperdicia XP.
- **Bono de racha**: +3 % por victoria seguida, con un máximo de +15 %.

**Hábitos malos**

- *No caí*: +0,75 XP × peso para Mentalidad, con un máximo de 3 XP al día.
- *Caí*: −2,5 XP × peso repartido entre los atributos del hábito, con un tope total de 8 XP al día. Se recupera con uno o dos buenos días y nunca se baja del piso de 40.

**Rendimientos decrecientes**

```
valor = 50 + 49 × (1 − e^(−XP/150))
```

| Tramo | XP necesario |
|---|---|
| 50 → 55 | 16,1 |
| 60 → 65 | 20,6 |
| 70 → 75 | 28,4 |
| 80 → 85 | 45,8 |
| 90 → 95 | 121,6 |

Con días perfectos (10 XP al día), un atributo llega a 60 en unas 3–4 semanas, a 70 en unos 2 meses y a 80 en más de 3 meses. El 99 no se alcanza en la práctica.

**Media y resultado**

- La media es el promedio ponderado de los atributos según la posición. Cada fila suma 100 %; por ejemplo, el DEL pesa Tiro 30 %, Ritmo 22 % y Regate 20 %.
- Cambiar de posición solo cambia los pesos de la media, no los atributos.
- **Rendimiento** = (peso de buenos hechos + peso de malos evitados) / peso total.
  - Victoria: ≥ 75 %.
  - Empate: ≥ 40 %.
  - Derrota: < 40 %.
- Un día sin ninguna marca cuenta como *no presentado*. Desde el 3.er día seguido así, se pierde 0,5 XP por atributo y por día. Es un desgaste leve, no un castigo duro.

**Antitrampas (por qué es justo)**

- **Ventana de edición (el VAR)**: solo se puede marcar hoy y ayer. Los días anteriores quedan **cerrados** en jornadas congeladas.
- Un hábito cuenta desde el día en que se ficha, así que no sirve rellenar el pasado.
- Tipo, atributos y dificultad se pueden cambiar solo el día de creación. Cada marca guarda una copia de las reglas, de modo que editar después no reescribe el pasado.
- El estado se recalcula de forma determinista desde los registros: marcar y desmarcar mil veces deja exactamente el mismo resultado.
- Archivar o eliminar surte efecto desde el día siguiente. Eliminar no borra los puntos ganados o perdidos, porque es un borrado lógico.
- Plantilla máxima de 12 hábitos activos.
- El ranking es opcional, exige al menos 3 jornadas y ordena por % de forma de 7 días. Así no gana quien tiene más hábitos ni quien empezó antes.

Los números viven en `habits/game.py` (motor puro, sin base de datos) y la página del Reglamento los lee de ahí, así que el documento y el código no se desincronizan.

## Datos existentes

Las migraciones `0002_modo_jugador` y `0003_rellenar_datos_legados` conservan usuarios, hábitos y registros:

- Los hábitos existentes quedan en Mentalidad, dificultad media, y se pueden configurar **una vez**.
- Los registros reciben su copia de reglas.
- Los hábitos archivados conservan la fecha.

Al entrar, cada usuario existente crea su jugador y su carrera empieza ese día. Las rachas y el historial previos siguen visibles.

## Stack

- Python 3.13 / **Django 5.2**, **PostgreSQL** en producción (`DATABASE_URL` vía dj-database-url) y SQLite en local.
- gunicorn + WhiteNoise. CSS y JS propios, sin frameworks ni CDN de JavaScript. Gráficas en SVG generado en el servidor.
- Zona horaria `America/Bogota`.

## Desarrollo local

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

### Pruebas

```bash
python manage.py test
```

Son 50 pruebas y cubren:

- El motor: curva, presupuesto, topes, penalizaciones, inactividad, resultados y bono.
- La carrera con base de datos: ventana de edición, jornadas congeladas, copias de reglas, archivo y borrado, y que marcar y desmarcar no permita sumar puntos de más.
- El ranking, el aislamiento entre usuarios y todas las vistas.

## Variables de entorno

| Variable | Producción | Descripción |
|---|---|---|
| `DATABASE_URL` | sí | Cadena de conexión de PostgreSQL |
| `SECRET_KEY` | sí | Clave secreta de Django |
| `DEBUG` | sí | `False` en producción |
| `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` | opcional | En Render se agrega solo `RENDER_EXTERNAL_HOSTNAME` |

## Despliegue en Render

`render.yaml` (Blueprint) define el servicio web y la base `habit-tracker-db`:

- Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
- Start: `python manage.py migrate --noinput && gunicorn config.wsgi:application`
- Health check: `/salud/`

Cada push a `main` despliega automáticamente.

> En el plan gratuito, el servicio se duerme tras ~15 minutos sin tráfico y la base de datos gratuita vence a los 30 días.

## Estructura

```
habits/game.py       # motor de juego puro: atributos, curva, presupuesto, topes, resultados
habits/career.py     # carrera: jornadas congeladas, ventana de edición, forma, insignias, ranking
habits/charts.py     # radar y gráfica de evolución (SVG)
habits/models.py     # Player, Habit, HabitLog (con copia de reglas), Jornada
habits/views.py      # jornada, jugador, ranking, reglamento, hábitos
templates/game/      # carta, constructor del jugador, perfil, ranking, reglamento
static/              # CSS y JS propios
```
