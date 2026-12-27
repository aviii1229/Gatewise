Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
Name "Gatewise"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\Gatewise"
RequestExecutionLevel user
SetCompressor zlib
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Gatewise"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\runtime\pythonw.exe"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchGatewise
!define MUI_FINISHPAGE_RUN_TEXT "Open Gatewise"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "Gatewise requires 64-bit Windows."
    Abort
  ${EndIf}
FunctionEnd

!macro StopApp
  IfFileExists "$INSTDIR\desktop.py" 0 stopped
  ExecWait '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\desktop.py" stop' $0
  StrCmp $0 0 stopped
  Abort "Close Gatewise and retry."
  stopped:
!macroend

Section "Gatewise and desktop shortcut" SEC_MAIN
  SectionIn RO
  !insertmacro StopApp
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*.*"
  CreateDirectory "$INSTDIR\recordings"
  CreateDirectory "$SMPROGRAMS\Gatewise"
  CreateShortcut "$DESKTOP\Gatewise.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\desktop.py"'
  CreateShortcut "$SMPROGRAMS\Gatewise\Gatewise.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\desktop.py"'
  CreateShortcut "$SMPROGRAMS\Gatewise\Set up live mode.lnk" "$INSTDIR\runtime\python.exe" '"$INSTDIR\desktop.py" setup'
  CreateShortcut "$SMPROGRAMS\Gatewise\Stop Gatewise.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\desktop.py" stop'
  CreateShortcut "$SMPROGRAMS\Gatewise\Instructions.lnk" "$INSTDIR\Windows.txt"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "Gatewise"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
SectionEnd

Section /o "Start monitoring in background at sign-in"
  CreateShortcut "$SMSTARTUP\Gatewise.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\desktop.py" background'
SectionEnd

Section "Uninstall"
  !insertmacro StopApp
  Delete "$DESKTOP\Gatewise.lnk"
  Delete "$SMSTARTUP\Gatewise.lnk"
  Delete "$SMPROGRAMS\Gatewise\Gatewise.lnk"
  Delete "$SMPROGRAMS\Gatewise\Set up live mode.lnk"
  Delete "$SMPROGRAMS\Gatewise\Stop Gatewise.lnk"
  Delete "$SMPROGRAMS\Gatewise\Instructions.lnk"
  RMDir "$SMPROGRAMS\Gatewise"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\static"
  RMDir /r "$INSTDIR\models"
  !include "${DELETE_LIST}"
  Delete "$INSTDIR\Uninstall.exe"
  DeleteRegKey HKCU "${REGKEY}"
  RMDir "$INSTDIR"
SectionEnd

Function LaunchGatewise
  Exec '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\desktop.py"'
FunctionEnd
