Unicode True
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 32
Name "MarketFlow"
OutFile "${OUTPUT}"
Caption "MarketFlow ${VERSION} 安装"
InstallDir "$LOCALAPPDATA\Programs\MarketFlow"
BrandingText "MarketFlow  ·  Windows x64"
AutoCloseWindow true
VIProductVersion "${NUMERIC}"
VIAddVersionKey "ProductName" "MarketFlow"
VIAddVersionKey "FileDescription" "MarketFlow Windows 安装程序"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MarketFlow contributors"
ShowInstDetails nevershow
ShowUninstDetails nevershow

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "nsDialogs.nsh"
!define MUI_ICON "MarketFlow.ico"
!define MUI_UNICON "MarketFlow.ico"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MarketFlow"

Page custom Welcome LeaveWelcome
!insertmacro MUI_PAGE_INSTFILES
!define MUI_UNCONFIRMPAGE_TEXT_TOP "此操作将卸载 MarketFlow 程序和快捷方式。项目、密钥配置、模型及备份将保留在个人数据文件夹中。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Var Instance
Var Sandbox
Var DesktopLink
Var CreateLink
Var ShortcutFolder
Var MenuFolder

!macro stopWith message
    MessageBox MB_OK|MB_ICONSTOP "${message}" /SD IDOK
    SetErrorLevel 1
    Abort
!macroend

!macro lockDesktop
    SetShellVarContext current
    SetRegView 64
    System::Call 'kernel32::CreateMutexW(p 0, i 1, w "Local\MarketFlow.Desktop.1") p.r0 ?e'
    Pop $1
    ${If} $0 == 0
    ${OrIf} $1 == 183
        !insertmacro stopWith "请先从系统托盘右键点击 MarketFlow，选择「安全退出」，等待图标消失后再试。"
    ${EndIf}
    StrCpy $Instance $0
!macroend

Function .onInit
    StrCpy $CreateLink 1
    ${IfNot} ${RunningX64}
        !insertmacro stopWith "请在 64 位 Windows 10 或 Windows 11 上安装。"
    ${EndIf}
    ${IfNot} ${AtLeastWin10}
        !insertmacro stopWith "当前系统版本过低。请使用 Windows 10 或 Windows 11。"
    ${EndIf}
    !insertmacro lockDesktop
    ReadRegDWORD $0 HKLM "SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full" "Release"
    ${If} $0 < 528040
        !insertmacro stopWith "需要 .NET Framework 4.8 或更新版本。请先完成 Windows 更新，再重新运行安装程序。"
    ${EndIf}
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\MarketFlow"
    StrCpy $ShortcutFolder "$DESKTOP"
    StrCpy $MenuFolder "$SMPROGRAMS"
    ; Verification uses the same files and upgrade code without touching the user shell.
    ${If} ${Silent}
        ${GetParameters} $R0
        ClearErrors
        ${GetOptions} $R0 "/VERIFY" $R1
        ${IfNot} ${Errors}
            StrCpy $Sandbox "1"
            StrCpy $INSTDIR "$EXEDIR\InstallTest"
            StrCpy $ShortcutFolder "$INSTDIR\Desktop"
            StrCpy $MenuFolder "$INSTDIR\Menu"
        ${Else}
            !insertmacro stopWith "请双击运行安装程序。"
        ${EndIf}
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\*.*"
    ${AndIfNot} ${FileExists} "$INSTDIR\app\marketflow.package"
        !insertmacro stopWith "安装目录已有其他文件。为保护原有文件，本次安装已停止。"
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\incoming\*.*"
    ${OrIf} ${FileExists} "$INSTDIR\previous\*.*"
        !insertmacro stopWith "发现未完成的安装。请检查安装目录中的 incoming 和 previous 文件夹。"
    ${EndIf}
FunctionEnd

Function Welcome
    !insertmacro MUI_HEADER_TEXT "安装 MarketFlow" "本机内容工作台   /   ${VERSION}   ·   Windows x64"
    nsDialogs::Create 1018
    Pop $0
    ${NSD_CreateLabel} 0 5u 100% 25u "安装后自动打开浏览器。内置运行环境和虚构示例，无需另装 Python 或 Node.js，无需登录即可使用本地模板。"
    Pop $0
    ${NSD_CreateLabel} 0 38u 100% 13u "安装位置（仅当前 Windows 用户）"
    Pop $0
    ${NSD_CreateLabel} 0 52u 100% 23u "$INSTDIR"
    Pop $0
    ${NSD_CreateCheckbox} 0 79u 100% 13u "创建桌面快捷方式"
    Pop $DesktopLink
    ${NSD_Check} $DesktopLink
    ${NSD_CreateLabel} 0 106u 100% 35u "升级和卸载会保留个人数据。关闭网页后，右键系统托盘图标并选择「安全退出」即可停止服务。"
    Pop $0
    GetDlgItem $0 $HWNDPARENT 1
    SendMessage $0 ${WM_SETTEXT} 0 "STR:安装并启动"
    nsDialogs::Show
FunctionEnd

Function LeaveWelcome
    ${NSD_GetState} $DesktopLink $CreateLink
FunctionEnd

Function .onInstSuccess
    StrCpy $0 $Instance
    System::Call 'kernel32::ReleaseMutex(p r0)'
    System::Call 'kernel32::CloseHandle(p r0)'
    IfSilent done
    Exec '"$INSTDIR\app\MarketFlow.exe"'
    done:
FunctionEnd

Section
    SetOutPath "$INSTDIR\incoming"
    ClearErrors
    File /r "payload\*"
    IfErrors failed
    SetOutPath "$INSTDIR"
    ${If} ${FileExists} "$INSTDIR\app\marketflow.package"
        Rename "$INSTDIR\app" "$INSTDIR\previous"
        IfErrors failed
    ${EndIf}
    Rename "$INSTDIR\incoming" "$INSTDIR\app"
    IfErrors restore
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    IfErrors rollback
    ${If} ${FileExists} "$INSTDIR\previous\marketflow.package"
        RMDir /r "$INSTDIR\previous"
    ${EndIf}
    ${If} $Sandbox == "1"
        CreateDirectory "$ShortcutFolder"
        CreateDirectory "$MenuFolder"
        FileOpen $0 "$INSTDIR\verify.sandbox" w
        FileClose $0
    ${Else}
        WriteRegStr HKCU "${UNKEY}" "DisplayName" "MarketFlow"
        WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
        WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\app\MarketFlow.exe"
        WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
        WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
        WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
        WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
    ${EndIf}
    SetOutPath "$INSTDIR\app"
    CreateShortcut "$MenuFolder\MarketFlow.lnk" "$INSTDIR\app\MarketFlow.exe"
    ${If} $CreateLink == 1
        CreateShortcut "$ShortcutFolder\MarketFlow.lnk" "$INSTDIR\app\MarketFlow.exe"
    ${EndIf}
    Goto done
    rollback:
        Rename "$INSTDIR\app" "$INSTDIR\incoming"
    restore:
        IfFileExists "$INSTDIR\previous\marketflow.package" 0 failed
        Rename "$INSTDIR\previous" "$INSTDIR\app"
    failed:
        SetOutPath "$INSTDIR"
        RMDir /r "$INSTDIR\incoming"
        !insertmacro stopWith "安装未完成。请检查磁盘空间和文件权限，关闭正在运行的 MarketFlow 后重试。"
    done:
SectionEnd

Function un.onInit
    !insertmacro lockDesktop
    StrCpy $ShortcutFolder "$DESKTOP"
    StrCpy $MenuFolder "$SMPROGRAMS"
    ${If} ${FileExists} "$INSTDIR\verify.sandbox"
        ${GetFileName} "$INSTDIR" $0
        ${If} $0 != "InstallTest"
            !insertmacro stopWith "无法确认测试目录。"
        ${EndIf}
        StrCpy $Sandbox "1"
        StrCpy $ShortcutFolder "$INSTDIR\Desktop"
        StrCpy $MenuFolder "$INSTDIR\Menu"
    ${ElseIf} $INSTDIR != "$LOCALAPPDATA\Programs\MarketFlow"
        !insertmacro stopWith "请从 Windows 的已安装应用列表卸载 MarketFlow。"
    ${EndIf}
    ${IfNot} ${FileExists} "$INSTDIR\app\marketflow.package"
        !insertmacro stopWith "无法确认安装目录，已停止卸载。"
    ${EndIf}
FunctionEnd

Section "Uninstall"
    SetOutPath "$TEMP"
    RMDir /r "$INSTDIR\app"
    IfFileExists "$INSTDIR\app\*.*" 0 removed
        !insertmacro stopWith "部分程序文件仍在使用，请关闭 MarketFlow 后重试。"
    removed:
    Delete "$ShortcutFolder\MarketFlow.lnk"
    Delete "$MenuFolder\MarketFlow.lnk"
    ${If} $Sandbox == "1"
        Delete "$INSTDIR\verify.sandbox"
        RMDir "$ShortcutFolder"
        RMDir "$MenuFolder"
    ${Else}
        DeleteRegKey HKCU "${UNKEY}"
    ${EndIf}
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
