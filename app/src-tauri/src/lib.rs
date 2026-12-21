//! Parte nativa de Focus (Rust). Por ahora hace dos cosas:
//!   1. Crea o actualiza la base SQLite al arrancar (plugin SQL + migraciones de db/migraciones).
//!   2. Arranca el motor de Python como programa hijo ("sidecar") y hace de puente:
//!      las órdenes de la ventana van al stdin del motor, y cada línea JSON que el motor
//!      escribe en stdout llega a la ventana como un evento "motor" (decisión 0003).

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use tauri_plugin_sql::{Migration, MigrationKind};

/// La base vive en la carpeta de configuración de la app (%APPDATA%\uy.focus.app\focus.db).
const BASE: &str = "sqlite:focus.db";

/// El motor corriendo: su entrada (para mandarle órdenes) y el proceso (para cerrarlo al salir).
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
    ]
}

/// En desarrollo, el motor se corre desde el repo con uv. En el instalador esto va a ser el
/// ejecutable de PyInstaller incluido como sidecar (decisión 0003).
fn raiz_del_repo() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..")
}

fn arrancar_motor(app: &AppHandle) -> Result<Motor, String> {
    let base = app
        .path()
        .app_config_dir()
        .map_err(|e| e.to_string())?
        .join("focus.db");

    let mut comando = Command::new("uv");
    comando
        .args(["run", "python", "-m", "motor", "--base"])
        .arg(&base)
        .current_dir(raiz_del_repo())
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
        .map_err(|e| format!("No pude arrancar el motor (¿está uv instalado?): {e}"))?;

    // Cada línea que el motor escribe en stdout es un evento JSON: se lo pasamos a la ventana.
    let salida = proceso.stdout.take().expect("stdout del motor");
    let app_eventos = app.clone();
    std::thread::spawn(move || {
        for linea in BufReader::new(salida).lines().map_while(Result::ok) {
            match serde_json::from_str::<Value>(&linea) {
                Ok(evento) => {
                    let _ = app_eventos.emit("motor", evento);
                }
                Err(_) => eprintln!("[motor] línea que no es JSON: {linea}"),
            }
        }
        let _ = app_eventos.emit("motor", json!({ "evento": "motor_cerrado" }));
    });

    // stderr son los registros de Python: van a la consola donde corre `npm run tauri dev`.
    let errores = proceso.stderr.take().expect("stderr del motor");
    std::thread::spawn(move || {
        for linea in BufReader::new(errores).lines().map_while(Result::ok) {
            eprintln!("[motor] {linea}");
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
        let _ = proceso.kill();
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(
            tauri_plugin_sql::Builder::default()
                .add_migrations(BASE, migraciones())
                .build(),
        )
        .setup(|app| {
            // El plugin SQL ya aplicó las migraciones (está en "preload"), así que el motor encuentra las tablas.
            let motor = arrancar_motor(app.handle())?;
            app.manage(motor);
            Ok(())
        })
        // La botonera es otra ventana: sin esto, al cerrar la principal la app seguiría viva detrás de ella.
        .on_window_event(|ventana, evento| {
            if ventana.label() == "main" && matches!(evento, WindowEvent::Destroyed) {
                ventana.app_handle().exit(0);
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
