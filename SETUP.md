# Instalar Focus para probarlo

Focus captura el audio de tus clases, las transcribe en tu PC y arma resúmenes con Claude. Esta guía la sigue **Claude Code**: vos le pedís que la siga y él instala y revisa cada paso.

## Para vos (lo único que hacés a mano)

**Necesitás:**
- Windows 10 (versión 2004 o posterior) o Windows 11, de 64 bits, y unos 20 GB libres.
- Una cuenta en [platform.claude.com](https://platform.claude.com) con saldo cargado y una clave de API. Una suscripción a Claude (Pro o Max) no reemplaza esa clave: Focus paga por uso.
- [Claude Code](https://code.claude.com/docs/en/setup). El plan gratis no lo incluye. Podés entrar con una suscripción o con tu cuenta de platform.claude.com; en ese caso, la instalación también gasta saldo.

**Pasos:**
1. Abrí PowerShell e instalá Claude Code: `irm https://claude.ai/install.ps1 | iex`
2. Cerrá PowerShell, abrilo de nuevo y escribí `claude`. Iniciá sesión cuando te lo pida.
3. Pegale esto:

   > Cloná https://github.com/NachoVidal27/focus en la carpeta Focus de mi usuario y seguí el archivo SETUP.md hasta dejar Focus abierto. Explicame cada paso antes de hacerlo.

Windows te va a pedir permiso algunas veces para instalar programas. Lleva un buen rato: hay varios GB para bajar y la primera compilación es lenta.

**Tu clave de API nunca se escribe en el chat.** La cargás vos en Focus, en Ajustes, cuando ya esté abierto.

**Para saber antes de probarlo:**
- Las clases quedan solo en tu PC y todavía no hay copia de seguridad. El audio se borra a las 24 horas.
- A Claude va texto de tus clases, nunca el audio.
- Telegram es opcional. Si lo conectás, tus preguntas y fechas pasan por el servicio de Nacho.
- Avisá a tu docente y a tus compañeros si vas a transcribir una clase, según lo que pida tu universidad.

---

## Para Claude Code

Instalá Focus en esta PC y dejalo abierto. Seguí los pasos en orden.

**Reglas:**
- Hablale al usuario en español y en lenguaje simple. Antes de cada paso, contale en una línea qué vas a hacer.
- Antes de instalar algo, fijate si ya está. No desinstales ni bajes de versión nada que ya tenga.
- No pidas, leas ni guardes la clave de API. La escribe el usuario dentro de Focus.
- No desactives ninguna protección de Windows ni del antivirus. Si algo queda bloqueado, explicalo y dejá que decida el usuario.
- En PowerShell usá `npm.cmd` y no `npm`: Windows suele bloquear el segundo.
- No cambies el código para esquivar un error. Si un paso falla dos veces, pará y mostrale el error al usuario para que se lo pase a Nacho.
- Los comandos son de PowerShell. Después de instalar un programa, la terminal puede no encontrarlo hasta actualizar el PATH:

  ```powershell
  $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
  ```

### 1. Revisar la PC

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, BuildNumber, OSArchitecture
Get-CimInstance Win32_Processor | Select-Object Name
Get-CimInstance Win32_VideoController | Select-Object Name
[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
[math]::Round((Get-PSDrive ($env:SystemDrive[0])).Free / 1GB)
(Get-MpComputerStatus).SmartAppControlState
```

- **Windows:** `BuildNumber` tiene que ser 19041 o más, y el procesador Intel o AMD de 64 bits. En ARM no está probado: avisale y preguntale si quiere seguir.
- **Gráficos:** si no hay ninguno Intel, Focus funciona igual, pero transcribe con el procesador. Avisale que durante la clase puede usar cerca de la mitad del procesador y que Zoom podría trabarse.
- **RAM:** se probó con 16 GB. Con 8 GB o menos, avisale que puede ir lento.
- **Espacio:** con menos de 20 GB libres, avisale antes de seguir.
- **Control inteligente de aplicaciones:** si dice `On`, puede bloquear los programas que se compilan acá, y no admite excepciones. Explicale que la alternativa es apagarlo en Seguridad de Windows > Control de aplicaciones y navegador, que eso baja la protección de su PC, y que es decisión suya. Si no quiere, pará acá.

### 2. Instalar los programas

Instalá solo lo que falte:

| Programa | Para qué | Cómo saber si está | Cómo instalarlo |
|---|---|---|---|
| Git | Bajar Focus y sus versiones nuevas | `git --version` | `winget install --id Git.Git -e --source winget` |
| Node.js 22.12 o posterior | Las ventanas de Focus | `node --version` | `winget install --id OpenJS.NodeJS.LTS -e --source winget` |
| uv | Python y las librerías del motor | `uv --version` | `winget install --id astral-sh.uv -e --source winget` |
| C++ de Microsoft | Lo necesita Rust para compilar | ver abajo | ver abajo |
| Rust | La parte nativa de Focus | `cargo --version` | `winget install --id Rustlang.Rustup -e --source winget` |

No hace falta instalar Python: uv baja la versión que Focus necesita.

**C++ de Microsoft.** Está si este comando devuelve una carpeta:

```powershell
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
```

Si no devuelve nada, o no existe `vswhere.exe`, instalalo antes que Rust. Son varios GB:

```powershell
winget install --id Microsoft.VisualStudio.Community -e --source winget --force --override "--passive --wait --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.28000"
```

Si el instalador no reconoce ese SDK, usá el SDK de Windows 11 más nuevo que ofrezca.

**Rust.** Después de instalarlo: `rustup default stable-msvc`

### 3. Bajar Focus

Si todavía no estás en la carpeta del repo:

```powershell
git clone https://github.com/NachoVidal27/focus "$HOME\Focus"
Set-Location "$HOME\Focus"
```

No lo pongas dentro de OneDrive: sincronizaría miles de archivos temporales.

Los comandos que siguen se corren desde esa carpeta, salvo que se indique otra.

### 4. Instalar las librerías

```powershell
uv sync
npm.cmd install --prefix app
```

### 5. Bajar los modelos de transcripción

Son 1,1 GB. Si se corta, repetí el comando: sigue desde donde estaba.

```powershell
uv run hf download OpenVINO/whisper-small-int8-ov --revision 5b831719e093f86e1970be663e524fe001489f9b --local-dir models/openvino-small-int8
uv run hf download OpenVINO/whisper-large-v3-turbo-int8-ov --revision b568445dd5dc8c695bde596f8acbb4694fd6ba64 --local-dir models/openvino-large-v3-turbo-int8
```

El modelo del chat (130 MB) se baja solo la primera vez que se usa.

### 6. Comprobar que el motor funciona

```powershell
uv run python -m unittest discover tests
uv run python -c "from motor.audio import Transcriptor; [print(m, Transcriptor(f'models/openvino-{m}-int8').dispositivo) for m in ('small', 'large-v3-turbo')]"
```

Las pruebas tienen que terminar en `OK`; no gastan ni usan la clave. El segundo comando carga los dos modelos y dice dónde van a correr: `GPU.0` son los gráficos Intel y `CPU`, el procesador. Contale al usuario cuál le tocó.

### 7. Abrir Focus

```powershell
Set-Location app
npm.cmd run tauri dev
```

Corrélo en segundo plano, porque queda activo mientras Focus esté abierto. La primera vez compila todo y puede tardar varios minutos. Está listo cuando aparece la ventana de Focus y en la salida no hay errores de `[motor]`.

### 8. Terminar con el usuario

Pedile que haga esto en Focus, y ayudalo si algo falla:
1. En **Ajustes**, cargar su clave de API y elegir su tope de gasto mensual.
2. Hacer una prueba corta: poner un video de YouTube en Chrome, iniciar una clase eligiendo Chrome y ver que aparezca el texto. Al terminarla, Focus la vuelve a transcribir con el modelo grande y pide el resumen, que gasta unos centavos.

Al final, explicale lo de abajo.

## Uso de todos los días

- **Abrir Focus:** en PowerShell, `cd ~\Focus\app` y después `npm.cmd run tauri dev`. Esa ventana de PowerShell tiene que quedar abierta.
- **Cerrarlo del todo:** clic derecho en el ícono de Focus, al lado del reloj, y "Salir de Focus". La X solo lo esconde.
- **"Arrancar Focus con Windows":** dejalo apagado. En esta versión abriría una ventana vacía.
- **Actualizar:** cerrá Focus y, en la carpeta `Focus`, corré `git pull`, `uv sync` y `npm.cmd install --prefix app`. Tus clases no se tocan.
- **Si algo falla:** copiale a Nacho lo último que salió en PowerShell. Antes revisá que no haya nada privado.
- **Dónde están tus datos:** en `%APPDATA%\uy.focus.app`. Borrar la carpeta `Focus` no los borra.
