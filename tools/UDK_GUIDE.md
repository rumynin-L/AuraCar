# Guía: crear `AssemblyPET.upk` con UDK (paso manual)

Todo lo demás ya está hecho. Este es el único paso que se hace en una GUI: importar
`build/AssemblyPET.fbx` en el editor UDK y guardar el paquete `.upk` que el plugin
de BakkesMod cargará dentro del juego.

Dato: el `.upk` de ejemplo del plugin se creó con UDK Feb 2015 (su cabecera dice
`engine_ver=12791`, el build de esa versión). Usaremos exactamente esa.

## 1. Descargar UDK Feb 2015 (~1.9 GB)

- Internet Archive: https://archive.org/details/udkinstall-2015-02
- ModDB: https://www.moddb.com/engines/unreal-development-kit/downloads/february-2015-unreal-development-kit-udk
  (MD5: `790744c95a74626e7c381ccf13c88f9d`)

## 2. Instalar bajo Wine (prefix dedicado)

```bash
export WINEPREFIX="$HOME/.wine-udk"
winetricks -q vcrun2010 d3dx9      # runtimes que necesita el editor
winetricks -q remove_mono dotnet48 # .NET real: el editor usa un componente C# (UnrealEdCSharp)
wine "$HOME/Downloads/UDKInstall-2015-02.exe"   # o la ruta donde lo descargues
```

> Sin `dotnet48` el editor revienta al arrancar con
> `System.TypeLoadException: Could not load file or assembly 'UnrealEdCSharp'`
> (el `wine-mono` de Wine no puede con ensamblados C++/CLI).

Instala en la ruta por defecto, que es `C:\UDK\UDK-2015-01` (sí, el instalador de
Feb 2015 crea la carpeta `UDK-2015-01`; `Binaries/build.properties` debe decir
`EngineVersion=12791`).

> Importante: usa `$HOME` y **no** `~` en estas rutas. En algunos shells (p. ej. fish)
> el `~` no se expande y wine falla con `invalid directory ~/.wine-udk in WINEPREFIX`.

Abrir el editor:

```bash
export WINEPREFIX="$HOME/.wine-udk"
wine "C:/UDK/UDK-2015-01/Binaries/Win32/UDK.exe" editor
```

> Si el Win32 diera problemas, prueba el `Binaries/Win64/UDK.exe` con un prefix de 64 bits.

El sistema de archivos de Linux se ve desde UDK como la unidad `Z:`
(`Z:\home\mizu\Projects\CustomCar\build\...`).

## 3. Importar el FBX

1. Abre el **Content Browser**: *View → Browser Windows → Content Browser*
   (en esta versión ya no se llama "Generic Browser"). Su menú **File → Import...**
   está abajo a la izquierda, botón **Import**.
2. En el diálogo de archivos cambia el filtro (*Files of type*) a **All Files**
   (por defecto solo enseña `.upk` y no verás el `.fbx`). Navega a
   `Z:\home\mizu\Projects\CustomCar\build\AssemblyPET.fbx` y ábrelo.
3. En el diálogo de importación:
   - **Package**: escribe a mano `AssemblyPET` — ¡ojo! sale "MyPackage" por defecto
     y el `.upk` debe llamarse igual que su paquete o el plugin no lo encuentra.
   - **Group**: *(vacío)*
   - **Name**: `AssemblyPET`
   - Marca **Import Materials** e **Import Textures** (importa `CarPaintTex`, el gris
     oscuro `#323232`, y el material `CarPaint`).
   - Opciones del mesh: **Skeletal Mesh** activado, **Import Animations** desactivado.
     (El FBX trae un esqueleto de un solo hueso `root`: el modelo será 100% estático.)
4. Aceptar. En el Content Browser aparecerán: `AssemblyPET` (SkeletalMesh),
   `CarPaint` (Material), `CarPaintTex` (Texture2D) y algún asset auxiliar
   (PhysicsAsset, etc.). Son normales; no hay que borrarlos.

> No abras el editor mientras se esté instalando nada con winetricks en el prefix
> (p. ej. .NET): los `msiexec` reemplazan DLLs del sistema y el editor crashea.

## 4. Comprobar y guardar

1. **Pon el flag ANTES de abrir nada más**: en el Content Browser, doble clic
   sobre el **material** `CarPaint` (no sobre el mesh) → se abre el Material Editor
   → en su panel **Properties** busca la sección **Usage** → marca
   **Used with Skeletal Mesh** (`bUsedWithSkeletalMesh`) → botón verde **Accept**
   (si pide recompilar shaders, acepta). Cierra.
   - El slot `[0]` del SkeletalMesh ya viene asignado desde el import: **no lo
     toques** en el AnimSet Editor, esa interacción crashea el editor bajo Wine.
   - Si el shader fallara igualmente (*"Failed to compile ... SM3"*), crea un
     material limpio: clic derecho en el Content Browser → **New → Material**
     (nombre `CarPaintMat`, paquete `AssemblyPET`) → doble clic → en el editor de
     materiales añade un **TextureSample** con `CarPaintTex` (selecciónalo antes en
     el Content Browser) → arrastra su salida **RGB** a la entrada **Diffuse** del
     material → en propiedades marca **Used with Skeletal Mesh** → botón verde
     **Accept** → y asígnalo al slot `[0]` desde *Skeletal Mesh Properties*
     (clic derecho sobre el mesh en el Content Browser), que no usa el AnimSet Editor.
2. Verificación (opcional): doble clic en el SkeletalMesh `AssemblyPET` para verlo
   en el AnimSet Editor — el coche debe verse gris oscuro. Ojo: este editor es
   inestable bajo Wine (quejas de `VH_Manta_MorphTargets`), así que míralo y
   ciérralo sin tocar más.
3. **Guardar sin abrir el AnimSet Editor**: en el Content Browser, en el árbol
   **Packages** → clic derecho sobre `AssemblyPET` → **Save** (o *File →
   Save Current As...*). Se crea `AssemblyPET.upk` **sin cocinar** (no uses *Cook*
   ni *Make*; el ejemplo oficial del plugin es un paquete sin cocinar).
4. Copia el `.upk` resultante a `build/` (estará en
   `$HOME/.wine-udk/drive_c/UDK/UDK-2015-01/UDKGame/CookedPC/`, o donde lo guardaras):

   ```bash
   cp "$HOME/.wine-udk/drive_c/UDK/UDK-2015-01/UDKGame/CookedPC/AssemblyPET.upk" \
      build/
   ```

## 5. Instalar y probar

```bash
./tools/install_model.sh
```

Luego, en el juego (**freeplay** — BakkesMod no funciona en online desde el EAC de
abril 2026):

1. **F2** → pestaña **CustomCar** → en el combo del cuerpo **Octane (ID: 23)**
   selecciona **AssemblyPET** → *Refresh car model*.
2. El modelo debería sustituir al Octane, con sus ruedas incluidas y estáticas
   (las ruedas del juego se ocultan con `HideWheels: true`).

## 6. Solución de problemas

Todos estos casos se arreglan regenerando el FBX (sin tocar nada más) y repitiendo
los pasos 3–5 (al reimportar, acepta sobrescribir el paquete):

| Síntoma | Solución |
| --- | --- |
| Coche girado 90/180° | `blender -b -P tools/build_fbx.py -- --rot 90` (o 180/270) |
| Coche enorme/enano | `--length <uu>` (por defecto 118 = largo del Octane) o escala en el import de UDK |
| Flota o se hunde | `--ground <uu>` (por defecto -17 = suelo; más alto lo sube) |
| No aparece en el combo | El `.json` no está en `bakkesmod/bakkesmod/data/CustomCar/CustomCars/` o el `MeshPath` no coincide (`AssemblyPET.AssemblyPET`); mira `bakkesmod.log` |
| El coche sale de color raro (rosado/gris claro) | El color viene del parámetro `DefaultValue` (LinearColor) del material `CarPaint`; se ajusta al valor lineal deseado (ver `tools/build_fbx.py`, `--color`) |
| Crash al tocar el material en el AnimSet Editor | No lo toques: el slot `[0]` ya viene asignado por el import; el flag del material se pone desde el Material Editor (paso 4.1) |
| No se ve / gris de por defecto | Asigna `CarPaint` al slot `[0]` y acepta el flag `bUsedWithSkeletalMesh` (paso 4.2) |
| Quieres otro color | `--color AABBCC` en el script de Blender |

Para regenerar el FBX desde cero (por si cambias el modelo de FreeCAD):

```bash
cd /ruta/del/repositorio/CustomCar
freecadcmd tools/fcstd_to_obj.py             # FCStd -> build/assembly_raw.obj
blender -b -P tools/build_fbx.py             # OBJ  -> build/AssemblyPET.fbx + previews
```

Los renders de control quedan en `build/preview/` (frontal, lateral, cenital, trasera).
