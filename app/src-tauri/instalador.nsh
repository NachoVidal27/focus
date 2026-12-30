; Lo que el instalador de Tauri no hace solo: reemplazar la carpeta del motor entera. Al instalar encima, Tauri pisa
; los archivos que coinciden y deja los demás, y una librería vieja que quedó suelta puede romper el motor nuevo.

!macro QUITAR_MOTOR
  ; cierra Focus si está abierto (antes pregunta). El motor se cierra solo cuando Focus se cierra, pero puede tardar
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  ${If} ${FileExists} "$INSTDIR\motor\focus-motor.exe"
    ${For} $R9 1 30
      RMDir /r "$INSTDIR\motor"
      ${IfNot} ${FileExists} "$INSTDIR\motor\*.*"
        ${ExitFor}
      ${EndIf}
      Sleep 500
    ${Next}
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro QUITAR_MOTOR
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro QUITAR_MOTOR
!macroend

; Al desinstalar se borran los modelos (1,2 GB): se pueden volver a bajar. Las clases quedan, salvo que se marque la casilla.
; Al actualizar no se tocan. El instalador también puede correr este desinstalador antes de poner la versión nueva, y ahí
; lo corre desde la carpeta de Focus; cuando desinstala el usuario, corre desde una copia en la carpeta temporal.
!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
  ${AndIf} $EXEDIR != $INSTDIR
    RMDir /r "$LOCALAPPDATA\${BUNDLEID}\modelos"
  ${EndIf}
!macroend
