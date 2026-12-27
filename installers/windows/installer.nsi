; =============================================================================
; Cyber-Lab 1.0.0-beta.1 (Beta) - Windows x64 Modern UI 2 Installer
; Flyover Studio Tech (FS-Tech)
; =============================================================================
!include "MUI2.nsh"
!include "x64.nsh"

!define APP_NAME        "Cyber-Lab"
!define APP_PUBLISHER   "Flyover Studio Tech (FS-Tech)"
!define APP_VERSION     "1.0.0-beta.1"
!define APP_URL         "https://fs-tech.io/cyber-lab"
!define UNINST_KEY      "Software\Microsoft\Windows\CurrentVersion\Uninstall\FSTechCyberLab"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "${OUT_FILE}"
InstallDir "$PROGRAMFILES64\Flyover Studio Tech\Cyber-Lab"
InstallDirRegKey HKLM "Software\FlyoverStudioTech\CyberLab" "InstallDir"
RequestExecutionLevel admin
Unicode True
SetCompressor /SOLID lzma
SetCompressorDictSize 32

; Branding (Concept 1 Circuit Signal Icon + Emerald/Cyan Welcome & Header BMPs)
!define MUI_ICON "${ICON_FILE}"
!define MUI_UNICON "${ICON_FILE}"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${WELCOME_BMP}"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${WELCOME_BMP}"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_BITMAP "${HEADER_BMP}"
!define MUI_HEADERIMAGE_RIGHT
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TITLE "Welcome to ${APP_NAME} ${APP_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "This wizard installs the native Windows x64 edition of ${APP_NAME} — a local-first embedded hardware lab featuring 62+ parts inventory, internal esptool COM-port flashing, 2D PCB + 3D Three.js CAD, Workspace AI v2, 4-corner /projection calibration, Fleet OTA, EDU Teacher Grading, and a bundled MCP server.$\r$\n$\r$\nNo external Python or Node.js installation is required."

!define MUI_FINISHPAGE_RUN "$INSTDIR\CyberLab.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${APP_NAME}"

; Installer Pages
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${LICENSE_FILE}"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; Uninstaller Pages
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"

VIProductVersion "1.0.0.1"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileDescription" "${APP_NAME} Windows x64 Setup Wizard (Beta)"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileVersion" "1.0.0.1"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductVersion" "1.0.0-beta.1"
VIAddVersionKey /LANG=${LANG_ENGLISH} "LegalCopyright" "Copyright (c) 2025-2026 ${APP_PUBLISHER}"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "${APP_NAME} requires 64-bit Windows (x64)."
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd

Section "Cyber-Lab Native Core (Required)" SecCore
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /r "${STAGE_DIR}\*.*"

  ; Write installation metadata & Add/Remove Programs entries
  WriteRegStr HKLM "Software\FlyoverStudioTech\CyberLab" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "Software\FlyoverStudioTech\CyberLab" "Version" "${APP_VERSION}"

  WriteRegStr HKLM "${UNINST_KEY}" "DisplayName" "${APP_NAME} ${APP_VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${UNINST_KEY}" "URLInfoAbout" "${APP_URL}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\CyberLab.exe,0"
  WriteRegStr HKLM "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoRepair" 1

  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Start Menu Shortcuts" SecStartMenu
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\CyberLab.exe" "" "$INSTDIR\CyberLab.exe" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Cyber-Lab Headless Server.lnk" "$INSTDIR\cyber-lab-server.cmd" "" "$INSTDIR\AppIcon.ico" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Cyber-Lab MCP Server.lnk" "$INSTDIR\cyber-lab-mcp.cmd" "" "$INSTDIR\AppIcon.ico" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\AppIcon.ico" 0
SectionEnd

Section "Desktop Shortcut" SecDesktop
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\CyberLab.exe" "" "$INSTDIR\CyberLab.exe" 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "Installs native CyberLab.exe, embedded Python 3.12 x64 runtime (Flask, Waitress, esptool, pySerial, PyYAML, pypdf, Pillow), bundled Node.js MCP Server, 62-part inventory, 20-device registry, 3D CAD/PCB & EDU Teacher Edition."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecStartMenu} "Adds Start Menu shortcuts for Cyber-Lab Desktop, Headless Server, MCP Automation Server, and Uninstaller."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "Places a Cyber-Lab launch icon on your Desktop."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  SetRegView 64
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKLM "${UNINST_KEY}"
  DeleteRegKey HKLM "Software\FlyoverStudioTech\CyberLab"
SectionEnd
