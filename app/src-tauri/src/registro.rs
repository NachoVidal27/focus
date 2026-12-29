//! El registro de lo que va pasando. En desarrollo sale por la consola de `npm run tauri dev`. En la versión
//! instalada no hay consola: va a %LOCALAPPDATA%\uy.focus.app\logs\focus.log, para poder ver qué falló.
//!
//! Al llegar a 1 MB pasa a llamarse focus.anterior.log y se empieza otro, así nunca ocupa más de 2 MB.
//! No van claves ni texto de las clases: ni el motor ni la app los escriben en sus registros.

use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::SystemTime;

use tauri::{AppHandle, Manager};

const MAXIMO: u64 = 1_000_000;

struct Registro {
    carpeta: PathBuf,
    archivo: File,
    escrito: u64,
}

static REGISTRO: Mutex<Option<Registro>> = Mutex::new(None);

impl Registro {
    fn abrir(carpeta: PathBuf) -> std::io::Result<Self> {
        fs::create_dir_all(&carpeta)?;
        let archivo = OpenOptions::new().create(true).append(true).open(carpeta.join("focus.log"))?;
        let escrito = archivo.metadata()?.len();
        Ok(Self { carpeta, archivo, escrito })
    }

    fn anotar(self, linea: &str) -> std::io::Result<Self> {
        let mut r = self;
        if r.escrito >= MAXIMO {
            let carpeta = r.carpeta.clone();
            drop(r); // Windows no deja renombrar un archivo abierto
            fs::rename(carpeta.join("focus.log"), carpeta.join("focus.anterior.log"))?;
            r = Self::abrir(carpeta)?;
        }
        writeln!(r.archivo, "{linea}")?;
        r.escrito += linea.len() as u64 + 1;
        Ok(r)
    }
}

/// En desarrollo no hace nada: queda la consola.
pub fn abrir(app: &AppHandle) {
    if cfg!(debug_assertions) {
        return;
    }
    if let Ok(carpeta) = app.path().app_log_dir() {
        *REGISTRO.lock().unwrap() = Registro::abrir(carpeta).ok();
        let segundos = SystemTime::UNIX_EPOCH.elapsed().map(|d| d.as_secs()).unwrap_or(0);
        anotar(&format!("===== Focus {} · {segundos} =====", app.package_info().version));
    }
}

/// Si no se puede escribir (disco lleno, por ejemplo), se deja de registrar: no es motivo para que Focus falle.
pub fn anotar(linea: &str) {
    if cfg!(debug_assertions) {
        eprintln!("{linea}");
        return;
    }
    let mut registro = REGISTRO.lock().unwrap();
    *registro = registro.take().and_then(|r| r.anotar(linea).ok());
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn nunca_ocupa_mas_de_dos_archivos() {
        let carpeta = std::env::temp_dir().join(format!("focus-registro-{}", std::process::id()));
        let mut r = Registro::abrir(carpeta.clone()).unwrap();
        let linea = "x".repeat(100_000);
        for _ in 0..35 {
            r = r.anotar(&linea).unwrap();
        }
        r = r.anotar("la última").unwrap();
        drop(r);
        let tamanos: Vec<u64> = fs::read_dir(&carpeta).unwrap().map(|a| a.unwrap().metadata().unwrap().len()).collect();
        assert_eq!(tamanos.len(), 2);
        assert!(tamanos.iter().all(|t| *t <= MAXIMO + 200_000));
        assert!(fs::read_to_string(carpeta.join("focus.log")).unwrap().ends_with("la última\n"));
        fs::remove_dir_all(carpeta).unwrap();
    }
}
