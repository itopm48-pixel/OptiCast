---
title: Arquitectura del sistema
description: Estructura de carpetas, esquema de base de datos SQLite y flujo entre servidor, panel y TVs.
sidebar:
  order: 2
---

OptiCast separa la **administración privada** (panel web con sesiones y CSRF) de la **reproducción pública en red local** (manifiestos JSON y reproductor HTML/JS sin estado de sesión).

## Estructura del repositorio

```text
Carrusel/
├── app.py                  # Servidor Flask, manifiesto por pantalla y rutas de TVs
├── management.py           # Blueprint del panel, SQLite, horarios, timeline y API externa
├── requirements.txt        # Dependencia principal (Flask==3.0.0)
├── assets/                 # Recursos integrados (ej. ley-silla.png)
├── templates/
│   ├── index.html          # Reproductor de TV
│   ├── player.js           # Motor de doble buffer y reproducción (con audio / fallback)
│   ├── cache.js            # Caché offline en IndexedDB (hasta 24 MB/archivo, 32 MB total)
│   ├── schedule.js         # Evaluador local de horarios y turnos en UTC-06:00
│   ├── panel.html          # Panel de 3 pasos (Archivos, Carrusel, Avisos + Timeline)
│   ├── panel.css           # Estilos del panel y de la línea de tiempo
│   └── _panel_settings.html# Turnos, cuentas, URLs de TVs y clave de API externa
├── tests/                  # Pruebas unitarias en Python (unittest) y JS
├── scripts/                # Scripts de automatización de documentación
└── instance/               # Datos locales no versionados (SQLite, uploads/, claves)
```

## Flujo principal de datos

```mermaid
flowchart LR
    Admin["Panel Web / Departamentos"] -->|"POST /panel/*"| Mgmt["management.py + SQLite"]
    ExtApp["App Externa en Red"] -->|"POST /api/external/carousel + X-API-Key"| Mgmt
    Mgmt -->|"managed_manifest()"| App["app.py"]
    TV["Navegador de TV"] -->|"GET /pantalla"| App
    TV -->|"Poll 60s GET /api/pantallas/pantalla/media"| App
    TV -->|"Caché <= 24 MB"| IDB[("IndexedDB Local")]
```

## Modelo de datos (SQLite)

Todas las tablas se inicializan automáticamente en `instance/opticast.sqlite` al arrancar mediante `management.database()`:

| Tabla | Responsabilidad |
| --- | --- |
| `accounts` | Cuentas de administrador y una cuenta única por departamento (`admin = 0`). |
| `assets` | Metadatos de archivos subidos o integrados (`builtin`), ruta en `uploads/` y propietario. |
| `carousel_items` | Orden (`position`) y duración (`seconds`) independientes por pantalla. |
| `shifts` | Turnos laborales confirmados (`start`, `end`, `days`, `enabled`). |
| `schedules` | Avisos puntuales (`moment`) e intervalos (`window`), validados contra cruces de horario. |
| `external_items` | Rastreo de imágenes enviadas por la API externa con `group_key` y expiración (`expires_at`). |
| `migrations` | Registro idempotente de migraciones aplicadas. |

## Comportamiento del reproductor en TV

1. **Doble buffer (`#image0`/`#image1`, `#video0`/`#video1`):** precarga el siguiente elemento antes de ocultar el actual.
2. **Audio en videos:** los videos inician sin silencio (`muted = false`); si el navegador de la TV rechaza el autoplay con sonido, `player.js` reintenta automáticamente en silencio para evitar que el carrusel se detenga.
3. **Actualización sin recarga:** cada 60 segundos consulta el manifiesto usando `ETag` (`If-None-Match`). Si el `version` (SHA-256) cambia, actualiza la cola en caliente.
4. **Limpieza de externos expirados:** al generar el manifiesto en `managed_manifest()`, cualquier archivo en `external_items` cuyo `expires_at` haya vencido se elimina automáticamente de la base de datos y de `uploads/`.
