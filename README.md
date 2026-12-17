# AuraCar — AssemblyPET

Coche personalizado (**AssemblyPET**) para **Rocket League**, usable con
**BakkesMod** mediante el plugin
[CustomCar](https://github.com/smallest-cock/CustomCar). El repo incluye el
modelo fuente en FreeCAD, todo el pipeline de exportación y el `.upk` listo
para jugar.

**Este es el coche que sale en [este vídeo](https://youtu.be/td9qH8r4sLo).**

| Vista 3/4 frontal | Lateral | Cenital | Trasera |
| --- | --- | --- | --- |
| ![front34](build/preview/front34.png) | ![side](build/preview/side.png) | ![top](build/preview/top.png) | ![rear34](build/preview/rear34.png) |

## Requisitos

- Rocket League (Steam).
- [BakkesMod](https://bakkesmod.com/) instalado.
- El plugin [CustomCar](https://github.com/smallest-cock/CustomCar) de
  [@smallest-cock](https://github.com/smallest-cock) (MIT) — **v1.0.10**.
  **No va incluido en este repo**: descárgalo de su
  [página de releases](https://github.com/smallest-cock/CustomCar/releases)
  (`CustomCar.zip`, con `CustomCar.dll` + `install.bat`) o compílalo desde su
  código fuente.

## Instalación

### 1. Plugin (una sola vez)

- **Windows:** descargar
  [`CustomCar.zip` del release v1.0.10](https://github.com/smallest-cock/CustomCar/releases/download/v1.0.10/CustomCar.zip),
  extraerlo y ejecutar su `install.bat` (copia `CustomCar.dll` a la carpeta de
  plugins de BakkesMod y lo registra en `plugins.cfg`).
- **Linux (Proton / SteamTinkerLaunch):** `./install-linux.sh` — hace lo mismo
  que `install.bat`, y si no tienes `CustomCar.dll` en la raíz del repo la
  descarga automáticamente del release v1.0.10.
  Overrides: `BM=/ruta/a/bakkesmod/bakkesmod` y `CC_VERSION=vX.Y.Z`.

### 2. Modelo

1. Copiar `build/AssemblyPET.upk` a
   `<Rocket League>/TAGame/CookedPCConsole/mods/CustomCars/`
   (crear la carpeta `mods/CustomCars` si no existe).
2. Copiar `build/AssemblyPET.json` a
   `<BakkesMod>/data/CustomCar/CustomCars/`
   (en Windows: `%APPDATA%/bakkesmod/bakkesmod/data/CustomCar/CustomCars/`).
3. Abrir el juego, **F2 → pestaña CustomCar → seleccionar "AssemblyPET"** en el
   body (23 / Octane) → *Refresh*.

En Linux todo esto se automatiza con:

```bash
./tools/install_model.sh
```

> **Nota:** BakkesMod no funciona en partidas online (EAC); usa freeplay o
> partidas privadas.

## Estructura del repo

```
AssemblyPET.FCStd      Modelo 3D fuente (FreeCAD)
install-linux.sh       Instala el plugin de CustomCar en el prefijo de Proton
                       (descarga la DLL del release v1.0.10 si no la tienes)
build/
  AssemblyPET.upk      Paquete final para el juego
  AssemblyPET.json     Descriptor del coche para el plugin
  CarPaint.png         Textura de pintura
  preview/             Renders de control
tools/                 Scripts del pipeline y utilidades
  UDK_GUIDE.md         Guía completa para regenerar el .upk desde cero
```

## Compilar el modelo desde cero

El flujo completo está documentado en [`tools/UDK_GUIDE.md`](tools/UDK_GUIDE.md).
Resumen:

1. `freecadcmd tools/fcstd_to_obj.py` — tesela `AssemblyPET.FCStd` → `build/assembly_raw.obj`.
2. `blender -b -P tools/build_fbx.py` — OBJ → `build/AssemblyPET.fbx` + previews
   (opciones: `--length`, `--ground`, `--color`, `--rot`, `--max-tris`).
3. Importar el FBX en **UDK (Enero 2015)**, crear material `CarPaint` y guardar
   el paquete como `build/AssemblyPET.upk` (ver la guía).
4. `./tools/install_model.sh` y probar con `./tools/test_launch.sh build/AssemblyPET.upk`.

### Herramientas de terceros

- **FreeCAD**, **Blender** y **UDK 2015-01** se instalan por su cuenta.
- `tools/build_psk.py` (ruta alternativa PSK directo) necesita el esqueleto de
  referencia `Body_Octane_PremiumSkin_SK.psk`, que se extrae de tus propios
  ficheros del juego con [UE Viewer (`umodel`)](https://www.gildor.org/en/projects/umodel)
  y se coloca en `build/octane_ref/...`. **Ese fichero y cualquier asset
  extraído del juego no se suben a este repo** (ver `.gitignore`).

### Utilidades

`tools/fcstd_probe.py`, `inspect_fbx.py`, `check_fbx.py`, `inspect_upk.py`,
`mesh_walk.py`, `rl_open.py`, `ue3_dump.py`, `patch_upk.py` — inspección y
parcheo de FBX/UPK para depurar el pipeline.

## Aviso legal

Este proyecto **no incluye ningún asset de Rocket League** (Psyonix / Epic
Games) y no está afiliado ni respaldado por ellos. El material de referencia
del juego que necesite el tooling debe extraerlo cada usuario de su propia
copia del juego, solo para uso personal. Ver [`LICENSE`](LICENSE).

El plugin **CustomCar** no está incluido en este repo: pertenece a
[smallest-cock/CustomCar](https://github.com/smallest-cock/CustomCar)
(© 2026 smallest-cock, MIT) y se descarga desde su página de
[releases](https://github.com/smallest-cock/CustomCar/releases).
