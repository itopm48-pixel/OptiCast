---
title: "management.py"
description: "Panel local: cuentas, archivos privados y programación."
---

Panel local: cuentas, archivos privados y programación.

## Constantes

| Nombre | Valor |
| --- | --- |
| `SCREENS` | `('comedor', 'crosscutter', 'extrusion', 'vulcas', 'kalandria', 'confections')` |
| `WEEKDAYS` | `('Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo')` |
| `DEPARTMENT_COLORS` | `({'bg': '#0ea5e9', 'border': '#0284c7', 'text': '#ffffff'}, {'bg': '#f59e0b', 'border': '#d97706', 'text': '#ffffff'}...` |

## Funciones y rutas

### `department_color`

```python
def department_color(dept_name, dept_id = 0)
```

Asigna un color consistente de `DEPARTMENT_COLORS` para un departamento en la línea de tiempo.

*Definida en `management.py` línea 33.*

### `time_to_seconds`

```python
def time_to_seconds(clock_str)
```

Convierte una hora `'HH:MM'` en segundos transcurridos desde medianoche.

*Definida en `management.py` línea 39.*

### `schedule_intervals`

```python
def schedule_intervals(days, start, end, seconds, mode)
```

Calcula los intervalos `[inicio, fin)` en segundos dentro de la semana (0..604800).

Maneja avisos puntuales (`moment`), intervalos (`window`) y cruces de medianoche/domingo.

*Definida en `management.py` línea 45.*

### `check_schedule_conflict`

```python
def check_schedule_conflict(db, targets, days, start, end, seconds, mode, exclude_id = None)
```

Verifica que una programación no se cruce con otra activa en la misma TV y día.

Lanza `ValueError` con el detalle del anuncio en conflicto si hay solapamiento.

*Definida en `management.py` línea 74.*

### `database`

```python
def database()
```

*Definida en `management.py` línea 123.*

### `root_dir`

```python
def root_dir()
```

*Definida en `management.py` línea 176.*

### `api_key`

```python
def api_key()
```

Obtiene o genera en `instance/api.key` la clave secreta para la API externa.

*Definida en `management.py` línea 180.*

### `require_api_key`

```python
def require_api_key(fn)
```

Decorador que valida la clave de API en `X-API-Key` o `Authorization: Bearer`.

*Definida en `management.py` línea 197.*

### `validate_media_file`

```python
def validate_media_file(file)
```

Valida extensión y firma binaria (magic bytes) de imágenes y videos admitidos.

*Definida en `management.py` línea 212.*

### `cleanup_external_items`

```python
def cleanup_external_items(db, group_key = None, only_expired = False, defer_unlink = False)
```

Elimina de BD y disco los elementos externos expirados o pertenecientes a un `group_key`.

*Definida en `management.py` línea 229.*

### `current_user`

```python
def current_user()
```

*Definida en `management.py` línea 262.*

### `csrf`

```python
def csrf()
```

*Definida en `management.py` línea 266.*

### `protected`

```python
def protected(fn)
```

*Definida en `management.py` línea 272.*

### `owned_asset`

```python
def owned_asset(user, asset_id)
```

*Definida en `management.py` línea 284.*

### `selection`

```python
def selection(name, allowed)
```

*Definida en `management.py` línea 291.*

### `clock`

```python
def clock(value)
```

*Definida en `management.py` línea 298.*

### `number`

```python
def number(value, low, high)
```

*Definida en `management.py` línea 308.*

### `login`

```python
@panel.route('/login', methods=['GET', 'POST'])
def login()
```

Autentica a una cuenta de departamento o administrador mediante sesión segura.

*Definida en `management.py` línea 319.*

### `logout`

```python
@panel.post('/logout')
@protected
def logout(user)
```

Cierra la sesión actual del panel.

*Definida en `management.py` línea 335.*

### `home`

```python
@panel.get('/panel')
@protected
def home(user)
```

Renderiza el panel principal (`files`, `carousel`, `scheduled` con timeline, o `settings`).

*Definida en `management.py` línea 343.*

### `add_account`

```python
@panel.post('/panel/accounts')
@protected
def add_account(user)
```

Crea una nueva cuenta de departamento (solo administrador).

*Definida en `management.py` línea 404.*

### `upload`

```python
@panel.post('/panel/upload')
@protected
def upload(user)
```

Sube un archivo multimedia a la biblioteca del usuario y opcionalmente crea una programación.

*Definida en `management.py` línea 428.*

### `add_carousel`

```python
@panel.post('/panel/carousel')
@protected
def add_carousel(user)
```

Agrega un archivo de la biblioteca al carrusel habitual de una o varias TVs.

*Definida en `management.py` línea 464.*

### `update_carousel`

```python
@panel.post('/panel/carousel/<screen>/<asset_id>')
@protected
def update_carousel(user, screen, asset_id)
```

Reordena (`up`/`down`), actualiza duración (`save`) o retira (`remove`) un elemento del carrusel.

*Definida en `management.py` línea 487.*

### `update_asset`

```python
@panel.post('/panel/assets/<asset_id>')
@protected
def update_asset(user, asset_id)
```

Elimina un archivo propio (y sus carruseles/programaciones) o actualiza sus destinos.

*Definida en `management.py` línea 524.*

### `add_schedule`

```python
@panel.post('/panel/schedules')
@protected
def add_schedule(user)
```

Crea una programación de aviso (`moment`) o intervalo (`window`) validando cruces.

*Definida en `management.py` línea 556.*

### `duration`

```python
def duration()
```

*Definida en `management.py` línea 568.*

### `insert_program`

```python
def insert_program(user, asset)
```

*Definida en `management.py` línea 577.*

### `update_schedule`

```python
@panel.post('/panel/schedules/<schedule_id>')
@protected
def update_schedule(user, schedule_id)
```

Edita, pausa/reactiva o elimina una programación existente verificando conflictos.

*Definida en `management.py` línea 600.*

### `update_shift`

```python
@panel.post('/panel/shifts/<int:shift_id>')
@protected
def update_shift(user, shift_id)
```

Actualiza horario, días y estado activo de un turno (solo administrador).

*Definida en `management.py` línea 640.*

### `asset_path`

```python
def asset_path(row)
```

*Definida en `management.py` línea 659.*

### `asset_file`

```python
@panel.get('/media/<asset_id>')
def asset_file(asset_id)
```

Sirve el archivo multimedia si pertenece al usuario o está publicado en algún carrusel/aviso activo.

*Definida en `management.py` línea 666.*

### `external_carousel_sync`

```python
@panel.route('/api/external/carousel', methods=['POST', 'PUT'])
@require_api_key
def external_carousel_sync()
```

Sincroniza imágenes desde una app externa (`multipart/form-data`) con TTL y reemplazo por grupo.

*Definida en `management.py` línea 713.*

### `external_carousel_list`

```python
@panel.get('/api/external/carousel')
@require_api_key
def external_carousel_list()
```

Lista los elementos externos activos (limpiando primero los expirados).

*Definida en `management.py` línea 799.*

### `external_carousel_delete`

```python
@panel.delete('/api/external/carousel')
@require_api_key
def external_carousel_delete()
```

Elimina manualmente todos los elementos externos de un `group`.

*Definida en `management.py` línea 832.*

### `managed_manifest`

```python
def managed_manifest(screen)
```

Reproducción pública para las TVs; la administración usa cuentas.

*Definida en `management.py` línea 839.*

### `init_management`

```python
def init_management(app)
```

Registra el blueprint `panel`, configura límites/clave de sesión y el comando `create-admin`.

*Definida en `management.py` línea 872.*
