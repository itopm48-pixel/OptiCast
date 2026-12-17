---
title: Primeros pasos e instalación
description: Requisitos, instalación, variables de entorno y ejecución de OptiCast.
sidebar:
  order: 1
---

OptiCast es un servidor web ligero escrito en **Python** y **Flask** que administra imágenes, videos, carruseles y avisos programados para televisiones conectadas a la red local.

## Requisitos

- **Python 3.10 o posterior**, con `pip` y soporte para entornos virtuales (`venv`).
- Dependencias de `requirements.txt`: `Flask==3.0.0`.
- Permisos de escritura en la raíz del proyecto para crear la carpeta `instance/` (base de datos SQLite, archivos subidos y claves).
- Un navegador moderno en cada televisión con acceso HTTP al puerto TCP `5001` del servidor.

## Instalación

### Linux / Raspberry Pi OS

```bash
git clone https://github.com/CarlosArguelloDev/OptiCast.git
cd OptiCast
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone https://github.com/CarlosArguelloDev/OptiCast.git
cd OptiCast
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Primera ejecución y usuario administrador

En una instalación nueva sin base de datos previa, crea la cuenta de administrador mediante el comando CLI de Flask:

```bash
python -m flask --app app create-admin
```

El comando solicita el usuario administrador y una contraseña de al menos **10 caracteres**.

Para iniciar el servidor en `0.0.0.0:5001`:

```bash
python app.py
```

## Variables de entorno y configuración

| Variable / Clave | Propósito | Valor por defecto |
| --- | --- | --- |
| `OPTICAST_API_KEY` | Clave secreta fija para la API externa (`/api/external/carousel`). | Si no se define, se genera automáticamente en `instance/api.key`. |
| `MAX_CONTENT_LENGTH` | Tamaño máximo por archivo subido (en bytes). | `67108864` (64 MB). |
| `DATA_DIR` | Ruta donde se almacenan `opticast.sqlite`, `uploads/`, `session.key` y `api.key`. | Carpeta `instance/` de Flask. |

## Direcciones de acceso

- **Panel de administración y departamentos:** `http://IP-DEL-SERVIDOR:5001/login`
- **Reproductores públicos en TVs:**
  - `http://IP-DEL-SERVIDOR:5001/comedor`
  - `http://IP-DEL-SERVIDOR:5001/crosscutter`
  - `http://IP-DEL-SERVIDOR:5001/extrusion`
  - `http://IP-DEL-SERVIDOR:5001/vulcas`
  - `http://IP-DEL-SERVIDOR:5001/kalandria`
  - `http://IP-DEL-SERVIDOR:5001/confections`

## Pruebas automatizadas

Para ejecutar la suite de pruebas unitarias de Python:

```bash
python -m unittest discover tests
```
