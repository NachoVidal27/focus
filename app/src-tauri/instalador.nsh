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
