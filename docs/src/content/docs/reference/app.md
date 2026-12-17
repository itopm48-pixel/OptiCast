---
title: "app.py"
description: "Servidor principal de OptiCast: publica los reproductores de TV y sus manifiestos JSON."
---

Servidor principal de OptiCast: publica los reproductores de TV y sus manifiestos JSON.

## Funciones y rutas

### `manifest_for`

```python
def manifest_for(pantalla)
```

Construye el manifiesto JSON de medios, programaciones y turnos para una TV.

Combina archivos heredados de `static/<pantalla>/` con los elementos administrados
en SQLite (`managed_manifest`) y calcula un hash SHA-256 (`version`) para ETag.
Devuelve `None` si el nombre de pantalla no es válido o no existe.

*Definida en `app.py` línea 14.*

### `pantalla_media`

```python
@app.route('/api/pantallas/<pantalla>/media')
def pantalla_media(pantalla)
```

Devuelve el manifiesto de reproducción en JSON con soporte `If-None-Match` (HTTP 304).

*Definida en `app.py` línea 52.*

### `pantalla`

```python
@app.route('/<pantalla>')
def pantalla(pantalla)
```

Renderiza el reproductor HTML/JS para la televisión indicada.

*Definida en `app.py` línea 65.*
