---
title: "Endpoints HTTP y API"
description: "Rutas web, de reproducción en TVs y API externa automática de OptiCast."
---

Listado generado automáticamente a partir de los decoradores de rutas en Flask (`app.py` y `management.py`).

| Método | Ruta | Controlador | Autenticación |
| --- | --- | --- | --- |
| `GET` | `/api/pantallas/<pantalla>/media` | `app.pantalla_media` | Público (red local) |
| `GET` | `/<pantalla>` | `app.pantalla` | Público (red local) |
| `GET, POST` | `/login` | `management.login` | Público (red local) |
| `POST` | `/logout` | `management.logout` | Sesión + CSRF |
| `GET` | `/panel` | `management.home` | Sesión + CSRF |
| `POST` | `/panel/accounts` | `management.add_account` | Sesión + CSRF |
| `POST` | `/panel/upload` | `management.upload` | Sesión + CSRF |
| `POST` | `/panel/carousel` | `management.add_carousel` | Sesión + CSRF |
| `POST` | `/panel/carousel/<screen>/<asset_id>` | `management.update_carousel` | Sesión + CSRF |
| `POST` | `/panel/assets/<asset_id>` | `management.update_asset` | Sesión + CSRF |
| `POST` | `/panel/schedules` | `management.add_schedule` | Sesión + CSRF |
| `POST` | `/panel/schedules/<schedule_id>` | `management.update_schedule` | Sesión + CSRF |
| `POST` | `/panel/shifts/<int:shift_id>` | `management.update_shift` | Sesión + CSRF |
| `GET` | `/media/<asset_id>` | `management.asset_file` | Público (red local) |
| `POST, PUT` | `/api/external/carousel` | `management.external_carousel_sync` | API Key (`X-API-Key`) |
| `GET` | `/api/external/carousel` | `management.external_carousel_list` | API Key (`X-API-Key`) |
| `DELETE` | `/api/external/carousel` | `management.external_carousel_delete` | API Key (`X-API-Key`) |
