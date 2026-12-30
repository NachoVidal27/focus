//! Parte nativa de Focus (Rust). Hace tres cosas:
//!   1. Crea o actualiza la base SQLite al arrancar (plugin SQL + migraciones de db/migraciones).
//!   2. Arranca el motor de Python como programa hijo ("sidecar") y hace de puente:
//!      las órdenes de la ventana van al stdin del motor, y cada línea JSON que el motor
//!      escribe en stdout llega a la ventana como un evento "motor" (decisión 0003).
//!   3. Deja Focus en la bandeja de Windows al cerrar la ventana, para que los recordatorios
//!      lleguen aunque no lo tengas abierto, y puede arrancarlo con Windows (decisión 0006).

mod registro;

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
use tauri_plugin_sql::{Migration, MigrationKind};

/// La base vive en la carpeta de configuración de la app (%APPDATA%\uy.focus.app\focus.db).
const BASE: &str = "sqlite:focus.db";
/// Lo que Windows le pasa a Focus cuando lo arranca al iniciar sesión.
const OCULTO: &str = "--oculto";

/// El motor corriendo: su entrada (para mandarle órdenes) y el proceso (para cerrarlo al salir).
/// Los dos en None: no pudo arrancar.
#[derive(Default)]
struct Motor {
    entrada: Mutex<Option<ChildStdin>>,
    proceso: Mutex<Option<Child>>,
}

/// Las tablas se definen en un solo lugar (db/migraciones) y las aplica la app. El motor solo se conecta.
fn migraciones() -> Vec<Migration> {
    vec![
        Migration {
            version: 1,
            description: "estructura inicial: clases, transcripciones y segmentos",
            sql: include_str!("../../../db/migraciones/0001_inicial.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 2,
            description: "resumenes con Claude y control de gasto",
            sql: include_str!("../../../db/migraciones/0002_resumenes.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 3,
            description: "marcas y pausas de la botonera",
            sql: include_str!("../../../db/migraciones/0003_marcas_y_pausas.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 4,
            description: "materias, horarios, eventos y fechas detectadas",
            sql: include_str!("../../../db/migraciones/0004_calendario.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 5,
            description: "idioma de cada materia y de cada clase",
            sql: include_str!("../../../db/migraciones/0005_idioma.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 6,
            description: "preguntas, respuestas y votos",
            sql: include_str!("../../../db/migraciones/0006_preguntas.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 7,
            description: "chat de la biblioteca: fragmentos, conversaciones y lo aprendido",
            sql: include_str!("../../../db/migraciones/0007_chat.sql"),
            kind: MigrationKind::Up,
        },
        Migration {
            version: 8,
            description: "glosario y material por materia",
            sql: include_str!("../../../db/migraciones/0008_material.sql"),
            kind: MigrationKind::Up,
        },
    ]
}

/// En desarrollo, el motor se corre desde el repo con uv y usa los modelos de ahí.
#[cfg(debug_assertions)]
fn comando_del_motor(_app: &AppHandle) -> Result<Command, String> {
    let mut comando = Command::new("uv");
    comando
        .args(["run", "python", "-m", "motor"])
        .current_dir(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(".."));
    Ok(comando)
}

/// En la versión instalada es el ejecutable de PyInstaller, que viene en la carpeta "motor" (ver
/// empaquetado/). Los modelos se bajan a %LOCALAPPDATA%: pesan 1,2 GB, y lo que está en %APPDATA%
/// puede copiarse de una PC a otra en las cuentas de una organización.
#[cfg(not(debug_assertions))]
fn comando_del_motor(app: &AppHandle) -> Result<Command, String> {
    let carpeta = app.path().resource_dir().map_err(|e| e.to_string())?.join("motor");
    let modelos = app.path().app_local_data_dir().map_err(|e| e.to_string())?.join("modelos");
    // Windows da la carpeta como \\?\C:\..., y no todas las librerías del motor entienden esa forma.
    let carpeta = PathBuf::from(carpeta.to_string_lossy().trim_start_matches(r"\\?\"));
    let mut comando = Command::new(carpeta.join("focus-motor.exe"));
    comando.arg("--modelos").arg(modelos).current_dir(carpeta);
    Ok(comando)
}

fn arrancar_motor(app: &AppHandle) -> Result<Motor, String> {
    let base = app
        .path()
        .app_config_dir()
        .map_err(|e| e.to_string())?
        .join("focus.db");

    let mut comando = comando_del_motor(app)?;
    comando
        .env("FOCUS_CLAVES", &app.package_info().name) // con qué nombre guarda las claves en Windows
        .arg("--base")
        .arg(&base)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        comando.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: que no se abra una consola negra
    }
    let mut proceso = comando
        .spawn()
        .map_err(|e| format!("{}: {e}", comando.get_program().to_string_lossy()))?;

    // Cada línea que el motor escribe en stdout es un evento JSON: se lo pasamos a la ventana.
    let salida = proceso.stdout.take().expect("stdout del motor");
    let app_eventos = app.clone();
    std::thread::spawn(move || {
        for linea in BufReader::new(salida).lines().map_while(Result::ok) {
            match serde_json::from_str::<Value>(&linea) {
                Ok(evento) => {
                    let _ = app_eventos.emit("motor", evento);
                }
                // sin la línea: podría traer texto de la clase
                Err(_) => registro::anotar(&format!("[motor] {} letras que no son JSON", linea.len())),
            }
        }
        registro::anotar("El motor se cerró");
        let _ = app_eventos.emit("motor", json!({ "evento": "motor_cerrado" }));
    });

    // stderr son los registros de Python.
    let errores = proceso.stderr.take().expect("stderr del motor");
    std::thread::spawn(move || {
        for linea in BufReader::new(errores).lines().map_while(Result::ok) {
            registro::anotar(&format!("[motor] {linea}"));
        }
    });

    Ok(Motor {
        entrada: Mutex::new(proceso.stdin.take()),
        proceso: Mutex::new(Some(proceso)),
    })
}

/// La ventana le manda una orden al motor, por ejemplo {"cmd": "iniciar", "clase_id": 3, "app": "Zoom.exe"}.
#[tauri::command]
fn motor_enviar(orden: Value, motor: State<Motor>) -> Result<(), String> {
    let mut entrada = motor.entrada.lock().unwrap();
    let entrada = entrada.as_mut().ok_or("El motor no está corriendo")?;
    writeln!(entrada, "{orden}").map_err(|e| e.to_string())?;
    entrada.flush().map_err(|e| e.to_string())
}

/// Muestra la ventana principal, venga de donde venga (bandeja, segundo doble clic en el ícono...).
fn mostrar(app: &AppHandle) {
    if let Some(ventana) = app.get_webview_window("main") {
        let _ = ventana.unminimize();
        let _ = ventana.show();
        let _ = ventana.set_focus();
    }
}

/// El ícono al lado del reloj: un clic abre Focus; el menú tiene la única forma de cerrarlo del todo.
fn crear_bandeja(app: &AppHandle) -> tauri::Result<()> {
    let abrir = MenuItem::with_id(app, "abrir", "Abrir Focus", true, None::<&str>)?;
    let salir = MenuItem::with_id(app, "salir", "Salir de Focus", true, None::<&str>)?;
    TrayIconBuilder::with_id("bandeja")
        .icon(app.default_window_icon().cloned().expect("ícono de la app"))
        .tooltip("Focus")
        .menu(&Menu::with_items(app, &[&abrir, &salir])?)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, evento| match evento.id.as_ref() {
            "abrir" => mostrar(app),
            "salir" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|bandeja, evento| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = evento {
                mostrar(bandeja.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

/// Al cerrar la app: cerramos la entrada del motor, que entonces corta la captura y guarda bien el
/// audio. Si en 15 segundos no terminó, lo cerramos a la fuerza.
fn cerrar_motor(motor: &Motor) {
    motor.entrada.lock().unwrap().take();
    if let Some(mut proceso) = motor.proceso.lock().unwrap().take() {
        let limite = Instant::now() + Duration::from_secs(15);
        while Instant::now() < limite {
            if let Ok(Some(_)) = proceso.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(200));
        }
        registro::anotar("El motor no terminó en 15 segundos: lo cierro a la fuerza");
        let _ = proceso.kill();
        let _ = proceso.wait();
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // Si Focus ya está corriendo (por ejemplo en la bandeja), abrirlo de nuevo muestra el que hay:
        // dos copias tendrían dos motores escribiendo la misma base.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _carpeta| mostrar(app)))
        .plugin(tauri_plugin_notification::init())
        // la ventana de Windows para elegir archivos
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec![OCULTO])))
        .plugin(
            tauri_plugin_sql::Builder::default()
                .add_migrations(BASE, migraciones())
                .build(),
        )
        .setup(|app| {
            // El plugin SQL ya aplicó las migraciones (está en "preload"), así que el motor encuentra las tablas.
            registro::abrir(app.handle());
            // Si no arranca, Focus se abre igual: se pueden ver las clases, y el aviso dice qué pasó.
            let motor = arrancar_motor(app.handle()).unwrap_or_else(|e| {
                registro::anotar(&format!("No pude arrancar el motor: {e}"));
                app.dialog()
                    .message(format!(
                        "No pude arrancar la parte de Focus que transcribe las clases. Cerrá Focus desde el ícono al lado \
                         del reloj y volvé a abrirlo. Si sigue igual, instalalo de nuevo: tus clases no se borran.\n\nDetalle: {e}"
                    ))
                    .title("Focus")
                    .kind(MessageDialogKind::Error)
                    .show(|_| {});
                Motor::default()
            });
            app.manage(motor);
            crear_bandeja(app.handle())?;
            // Al arrancar con Windows queda solo en la bandeja; abierto a mano, se muestra.
            if !std::env::args().any(|a| a == OCULTO) {
                mostrar(app.handle());
            }
            Ok(())
        })
        // La botonera es otra ventana: sin esto, al cerrar la principal la app seguiría viva detrás de ella.
        .on_window_event(|ventana, evento| {
            if ventana.label() != "main" {
                return;
            }
            match evento {
                // La X no cierra: esconde la ventana y Focus sigue en la bandeja, avisando.
                WindowEvent::CloseRequested { api, .. } => {
                    api.prevent_close();
                    let _ = ventana.hide();
                }
                WindowEvent::Destroyed => ventana.app_handle().exit(0),
                _ => {}
            }
        })
        .invoke_handler(tauri::generate_handler![motor_enviar])
        .build(tauri::generate_context!())
        .expect("no se pudo crear la app")
        .run(|app, evento| {
            if let RunEvent::Exit = evento {
                if let Some(motor) = app.try_state::<Motor>() {
                    cerrar_motor(&motor);
                }
            }
        });
}
