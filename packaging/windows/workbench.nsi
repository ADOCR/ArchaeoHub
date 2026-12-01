Unicode true
RequestExecutionLevel user
ManifestDPIAware true
ManifestLongPathAware true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!define PRODUCT_ID "ADOCR.ArchaeologyWorkbench"
!define PRODUCT_KEY "Software\ADOCR\ArchaeologyWorkbench"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ADOCR.ArchaeologyWorkbench"
Name "${PRODUCT_NAME} ${PRODUCT_VERSION}"
OutFile "${OUTPUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\${PRODUCT_NAME}"
InstallDirRegKey HKCU "${PRODUCT_KEY}" "InstallLocation"
VIProductVersion "${PRODUCT_VERSION}"
VIAddVersionKey "ProductName" "${PRODUCT_NAME}"
VIAddVersionKey "FileDescription" "Modular archaeology workbench"
VIAddVersionKey "FileVersion" "${PRODUCT_VERSION}"
!define MUI_ICON "${ICON_FILE}"
!define MUI_UNICON "${ICON_FILE}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\ArchaeoHub.exe"
!define MUI_FINISHPAGE_RUN_UNCHECKED
!insertmacro MUI_PAGE_WELCOME
!define MUI_LICENSEPAGE_CHECKBOX
!define MUI_LICENSEPAGE_TEXT_TOP "Lee las condiciones de los componentes de terceros incluidos. Los textos completos se conservan también en la instalación."
!define MUI_LICENSEPAGE_CHECKBOX_TEXT "Acepto las condiciones aplicables de los componentes de terceros."
!insertmacro MUI_PAGE_LICENSE "${THIRD_PARTY_NOTICE}"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE ValidateDestination
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "Spanish"
!insertmacro MUI_LANGUAGE "English"
Var TestMode
Var Parameters
Var OptionValue
Var DeleteFailed

!macro BinaryLockGuard PREFIX
Function ${PREFIX}CheckBinaryClosed
 Pop $1
 IfFileExists "$1" 0 lock_done
 ClearErrors
 FileOpen $0 "$1" a
 ${If} ${Errors}
  IfSilent +2
   MessageBox MB_ICONSTOP "Cierra ArchaeoHub y espera a que terminen sus tareas antes de actualizar o desinstalar. Se conservaron los archivos."
  SetErrorLevel 2
  Abort
 ${EndIf}
 FileClose $0
 lock_done:
FunctionEnd
!macroend
!insertmacro BinaryLockGuard ""
!insertmacro BinaryLockGuard "un."

Function .onInit
 SetShellVarContext current
 SetRegView 64
 ${IfNot} ${RunningX64}
  MessageBox MB_ICONSTOP "Esta versión requiere Windows 11 de 64 bits."
  SetErrorLevel 1
  Abort
 ${EndIf}
 ${IfNot} ${AtLeastWin10}
  MessageBox MB_ICONSTOP "Esta versión requiere Windows 11."
  SetErrorLevel 1
  Abort
 ${EndIf}
 ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
 ${If} $0 < 22000
  IfSilent +2
   MessageBox MB_ICONSTOP "Esta versión requiere Windows 11 de 64 bits."
  SetErrorLevel 1
  Abort
 ${EndIf}
 StrCpy $TestMode 0
 ${GetParameters} $Parameters
 IfSilent 0 third_party_ready
 ClearErrors
 ${GetOptions} $Parameters "/ACCEPTTHIRDPARTY=" $OptionValue
 ${If} $OptionValue != "1"
  SetErrorLevel 3
  Abort
 ${EndIf}
 third_party_ready:
 ClearErrors
 ${GetOptions} $Parameters "/TEST" $OptionValue
 ${IfNot} ${Errors}
  StrCpy $TestMode 1
 ${EndIf}
FunctionEnd

Function ValidateDestination
 ReadINIStr $0 "$INSTDIR\.workbench-install.ini" "Installation" "ProductId"
 ${If} $0 == "${PRODUCT_ID}"
  Return
 ${EndIf}
 FindFirst $0 $1 "$INSTDIR\*.*"
 check_folder:
 ${If} $1 == ""
  FindClose $0
  Return
 ${EndIf}
 ${If} $1 != "."
 ${AndIf} $1 != ".."
  FindClose $0
  IfSilent +2
   MessageBox MB_ICONSTOP "Elige una carpeta vacía o una instalación anterior de ArchaeoHub. No se modificó la carpeta."
  SetErrorLevel 1
  Abort
 ${EndIf}
 FindNext $0 $1
 Goto check_folder
FunctionEnd

Function CheckClosed
 Push "$INSTDIR\ArchaeoHub.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\ArchaeoWorkspace.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\CoordinateWorker.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\modules\catalog\engine\CatalogWorker.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\modules\coordinates\spreadsheets\SpreadsheetWorker.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\modules\transcription\engine\TranscriptionWorker.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\modules\documents\engine\DocumentWorker.exe"
 Call CheckBinaryClosed
 Push "$INSTDIR\modules\inventory\engine\InventoryWorker.exe"
 Call CheckBinaryClosed
FunctionEnd

Section "ArchaeoHub"
 Call ValidateDestination
 Call CheckClosed
 SetOverwrite on
 !include "${INSTALL_MANIFEST}"
 SetOutPath "$INSTDIR"
 WriteINIStr "$INSTDIR\.workbench-install.ini" "Installation" "ProductId" "${PRODUCT_ID}"
 WriteINIStr "$INSTDIR\.workbench-install.ini" "Installation" "Version" "${PRODUCT_VERSION}"
 WriteINIStr "$INSTDIR\.workbench-install.ini" "Installation" "TestMode" "$TestMode"
 WriteUninstaller "$INSTDIR\uninstall.exe"
 ${If} $TestMode != 1
  CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
  CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk" "$INSTDIR\ArchaeoHub.exe" "" "$INSTDIR\ArchaeoHub.exe" 0
  CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Espacio arqueológico.lnk" "$INSTDIR\ArchaeoWorkspace.exe" "" "$INSTDIR\ArchaeoWorkspace.exe" 0
  CreateShortCut "$DESKTOP\${PRODUCT_NAME}.lnk" "$INSTDIR\ArchaeoHub.exe" "" "$INSTDIR\ArchaeoHub.exe" 0
  CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Desinstalar.lnk" "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${PRODUCT_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${PRODUCT_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${PRODUCT_VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "ADOCR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\ArchaeoHub.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '$\"$INSTDIR\uninstall.exe$\"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '$\"$INSTDIR\uninstall.exe$\" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  System::Call 'shell32::SHChangeNotify(i0x08000000,i0,p0,p0)'
 ${EndIf}
SectionEnd

Function un.onInit
 SetShellVarContext current
 SetRegView 64
 ReadINIStr $0 "$INSTDIR\.workbench-install.ini" "Installation" "ProductId"
 ${If} $0 != "${PRODUCT_ID}"
  SetErrorLevel 1
  Abort
 ${EndIf}
 ReadINIStr $TestMode "$INSTDIR\.workbench-install.ini" "Installation" "TestMode"
 Push "$INSTDIR\ArchaeoHub.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\ArchaeoWorkspace.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\CoordinateWorker.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\modules\catalog\engine\CatalogWorker.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\modules\coordinates\spreadsheets\SpreadsheetWorker.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\modules\transcription\engine\TranscriptionWorker.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\modules\documents\engine\DocumentWorker.exe"
 Call un.CheckBinaryClosed
 Push "$INSTDIR\modules\inventory\engine\InventoryWorker.exe"
 Call un.CheckBinaryClosed
FunctionEnd

Section "Uninstall"
 StrCpy $DeleteFailed 0
 !include "${UNINSTALL_MANIFEST}"
 ${If} $DeleteFailed == 1
  SetErrorLevel 2
  Abort
 ${EndIf}
 ${If} $TestMode != 1
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk"
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\Espacio arqueológico.lnk"
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\Desinstalar.lnk"
  RMDir "$SMPROGRAMS\${PRODUCT_NAME}"
  Delete "$DESKTOP\${PRODUCT_NAME}.lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  DeleteRegKey HKCU "${PRODUCT_KEY}"
 ${EndIf}
 Delete "$INSTDIR\.workbench-install.ini"
 Delete "$INSTDIR\uninstall.exe"
 RMDir "$INSTDIR"
 ; Se conservan archivos del usuario, ajustes y herramientas externas; no se borra recursivamente.
SectionEnd
