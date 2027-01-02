# Prueba corta de la F9: ¿Power BI Desktop abre, carga datos y da imágenes en una máquina de GitHub?
# Solo con datos inventados. Se borra al terminar (docs/planes/2027-01-02-f9-tablero.md, Task 1).
param(
    [Parameter(Mandatory)]
    [ValidateSet('preparar', 'instalar', 'abrir', 'avisos', 'cargar', 'imagenes', 'guardar', 'reabrir', 'manejar', 'mirar')]
    [string]$Paso
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()

$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..' '..')).Path
$Datos = Join-Path $Raiz 'datos'
$Imagenes = Join-Path $Raiz 'imagenes'
$Proyecto = Join-Path $PSScriptRoot 'Prueba.pbip'
$Puente = Join-Path $PSScriptRoot 'node_modules' '@microsoft' 'powerbi-desktop-bridge-cli' 'dist' 'cli.js'
$Estado = Join-Path $env:RUNNER_TEMP 'estado.json'
$Instalador = Join-Path $env:RUNNER_TEMP 'PBIDesktopSetup_x64.exe'
$Instalado = Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop' 'bin' 'PBIDesktop.exe'
$ClaveWebView = 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'

function Responder([string]$Pregunta, [bool]$Si, [string]$Detalle) {
    $linea = "$Pregunta $(if ($Si) { 'Sí' } else { 'No' }): $Detalle"
    Write-Host $linea
    Add-Content -Path $env:GITHUB_STEP_SUMMARY -Value "- $linea" -Encoding utf8
    if (-not $Si) { exit 1 }
}

# Las imágenes van al registro en base64: desde donde se arma el tablero no se alcanzan los archivos.
function Escribir-Archivo([string]$Ruta) {
    $nombre = Split-Path -Leaf $Ruta
    $texto = [Convert]::ToBase64String([IO.File]::ReadAllBytes($Ruta))
    Write-Host "::group::$nombre, $((Get-Item $Ruta).Length) bytes"
    Write-Host "<<<$nombre"
    for ($i = 0; $i -lt $texto.Length; $i += 4000) {
        Write-Host $texto.Substring($i, [Math]::Min(4000, $texto.Length - $i))
    }
    Write-Host ">>>$nombre"
    Write-Host '::endgroup::'
}

function Capturar([string]$Nombre) {
    try {
        Add-Type -AssemblyName System.Windows.Forms, System.Drawing
        New-Item -ItemType Directory -Force $Imagenes | Out-Null
        $marco = [System.Windows.Forms.SystemInformation]::VirtualScreen
        $mapa = [System.Drawing.Bitmap]::new($marco.Width, $marco.Height)
        $lienzo = [System.Drawing.Graphics]::FromImage($mapa)
        $lienzo.CopyFromScreen($marco.Location, [System.Drawing.Point]::Empty, $marco.Size)
        $ruta = Join-Path $Imagenes "$Nombre.jpg"
        $mapa.Save($ruta, [System.Drawing.Imaging.ImageFormat]::Jpeg)
        $lienzo.Dispose()
        $mapa.Dispose()
        Escribir-Archivo $ruta
    } catch { Write-Host "captura ${Nombre}: $_" }
}

# Qué hay en pantalla, con los textos y botones de Power BI. Aparte, por si se demora.
function Ver-Ventanas {
    $trabajo = Start-ThreadJob {
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
        $todo = [System.Windows.Automation.Condition]::TrueCondition
        $escritorio = [System.Windows.Automation.AutomationElement]::RootElement
        foreach ($ventana in $escritorio.FindAll([System.Windows.Automation.TreeScope]::Children, $todo)) {
            $proceso = (Get-Process -Id $ventana.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName
            "ventana: $proceso · $($ventana.Current.ClassName) · $($ventana.Current.Name)"
            if ($proceso -ne 'PBIDesktop') { continue }
            $ventana.FindAll([System.Windows.Automation.TreeScope]::Descendants, $todo) |
                Where-Object { $_.Current.Name } | Select-Object -First 120 |
                ForEach-Object { "  $($_.Current.ControlType.ProgrammaticName -replace '^ControlType\.') · $($_.Current.Name)" }
        }
    }
    $null = Wait-Job $trabajo -Timeout 60
    Receive-Job $trabajo -ErrorAction Continue | ForEach-Object { Write-Host $_ }
    if ($trabajo.State -eq 'Running') { Write-Host 'la lista de ventanas tardó más de un minuto' }
}

# Oprime botones de Power BI por su nombre. Los de la barra de la ventana quedan por fuera (Y < 45),
# salvo que se pidan: ahí «Cerrar» es cerrar el programa.
function Oprimir([string[]]$Nombres, [int]$Desde = 45, [int]$Veces = 1, [switch]$Listar) {
    $trabajo = Start-ThreadJob -ArgumentList $Nombres, $Desde, $Veces, ([bool]$Listar) {
        param($Nombres, $Desde, $Veces, $Listar)
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
        $elemento = [System.Windows.Automation.AutomationElement]
        $deBoton = [System.Windows.Automation.PropertyCondition]::new($elemento::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
        $todo = [System.Windows.Automation.Condition]::TrueCondition
        foreach ($vez in 1..$Veces) {
            $hijos = [System.Windows.Automation.TreeScope]::Children
            $ventana = $elemento::RootElement.FindAll($hijos, $todo) |
                Where-Object { (Get-Process -Id $_.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName -eq 'PBIDesktop' } | Select-Object -First 1
            if (-not $ventana) { 'sin ventana de Power BI'; return }
            $botones = $ventana.FindAll([System.Windows.Automation.TreeScope]::Descendants, $deBoton)
            if ($Listar -and $vez -eq 1) {
                foreach ($b in $botones) {
                    $r = $b.Current.BoundingRectangle
                    if ($b.Current.Name -and -not $b.Current.IsOffscreen) { "  botón «$($b.Current.Name)» en $([int]$r.X),$([int]$r.Y) de $([int]$r.Width)×$([int]$r.Height)" }
                }
            }
            $este = $botones | Where-Object {
                $_.Current.Name -in $Nombres -and -not $_.Current.IsOffscreen -and $_.Current.BoundingRectangle.Y -ge $Desde -and $_.Current.IsEnabled
            } | Select-Object -First 1
            if (-not $este) { "no hay más botones «$($Nombres -join '», «')»"; return }
            $r = $este.Current.BoundingRectangle
            "oprime «$($este.Current.Name)» en $([int]$r.X),$([int]$r.Y)"
            $este.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            Start-Sleep -Milliseconds 1500
        }
    }
    $null = Wait-Job $trabajo -Timeout 60
    Receive-Job $trabajo -ErrorAction Continue | ForEach-Object { Write-Host $_ }
    if ($trabajo.State -eq 'Running') { Write-Host 'los botones tardaron más de un minuto' }
}

# Una imagen por página, tal como la da la herramienta de Microsoft.
function Retratar([string]$Nombre, [int]$Espera = 8000) {
    $carpeta = Join-Path $Imagenes $Nombre
    $idProceso = (Get-Content $Estado -Raw | ConvertFrom-Json).proceso
    & node $Puente screenshot-all --pid $idProceso --output-dir $carpeta --scale 1 --settle $Espera --wait-seconds 120 2>&1 |
        Out-String | Select-String '"status"|"message"|failures' | ForEach-Object { Write-Host ($_.Line -replace '\s+', ' ').Substring(0, [Math]::Min(300, ($_.Line -replace '\s+', ' ').Length)) }
    foreach ($archivo in Get-ChildItem $carpeta -Filter *.png -ErrorAction SilentlyContinue) {
        $nuevo = Join-Path $carpeta "${Nombre}_$($archivo.Name)"
        Move-Item $archivo.FullName $nuevo -Force
        Escribir-Archivo $nuevo
    }
}

function Abrir-Proyecto {
    $reloj = [System.Diagnostics.Stopwatch]::StartNew()
    & node $Puente open $Proyecto --timeout 60 2>&1 | Out-String | Select-String '"bridgeStatus".*' | ForEach-Object { Write-Host $_.Matches[0].Value }
    do {
        Start-Sleep 3
        $instancia = (Leer-Estado).instances | Where-Object serverName | Select-Object -First 1
    } until ($instancia -or $reloj.Elapsed.TotalMinutes -gt 3)
    @{ servidor = $instancia.serverName; proceso = $instancia.pid } | ConvertTo-Json | Set-Content $Estado
    Write-Host "abierto en $([Math]::Round($reloj.Elapsed.TotalSeconds)) s, motor $($instancia.serverName)"
}

function Cerrar-Proyecto {
    foreach ($proceso in Get-Process PBIDesktop -ErrorAction SilentlyContinue) {
        $null = $proceso.CloseMainWindow()
        if (-not $proceso.WaitForExit(40000)) {
            Capturar 'no_cierra'
            Oprimir 'No guardar', "Don't save", 'No'
            if (-not $proceso.WaitForExit(15000)) { Stop-Process -Id $proceso.Id -Force; Write-Host 'se cerró a la fuerza' }
        }
    }
    Start-Sleep 3
}

function Comprobar-Firma([string]$Ruta) {
    $firma = Get-AuthenticodeSignature $Ruta
    if ($firma.Status -ne 'Valid' -or $firma.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
        throw "$(Split-Path -Leaf $Ruta) no trae la firma de Microsoft: $($firma.Status)"
    }
    Write-Host "firma de Microsoft: $($firma.SignerCertificate.Subject)"
}

function Leer-Estado {
    $texto = & node $Puente status 2>$null | Out-String
    try { return $texto | ConvertFrom-Json } catch { Write-Host "status: $texto" }
}

# El motor también deja su puerto en un archivo, por si la herramienta de Microsoft no lo dice.
function Leer-Puerto {
    $carpetas = Join-Path $env:LOCALAPPDATA 'Microsoft' 'Power BI Desktop' 'AnalysisServicesWorkspaces'
    $archivo = Get-ChildItem $carpetas -Recurse -Filter 'msmdsrv.port.txt' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($archivo) { return ([IO.File]::ReadAllText($archivo.FullName, [Text.Encoding]::Unicode) -replace '\D') }
}

switch ($Paso) {
    'preparar' {
        Add-Type -AssemblyName System.Windows.Forms
        $proceso = [System.Diagnostics.Process]::GetCurrentProcess()
        Write-Host "Windows: $((Get-CimInstance Win32_OperatingSystem).Caption), PowerShell $($PSVersionTable.PSVersion)"
        Write-Host "sesión $($proceso.SessionId), interactiva: $([Environment]::UserInteractive), pantalla: $([System.Windows.Forms.Screen]::PrimaryScreen.Bounds)"
        Write-Host "memoria: $([Math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB, 1)) GB libres, WebView2: $((Get-ItemProperty $ClaveWebView -ErrorAction SilentlyContinue).pv)"
        Write-Host "node $(node --version), dotnet $(dotnet --list-sdks)"
        try { Set-DisplayResolution -Width 1920 -Height 1080 -Force; Start-Sleep 3 } catch { Write-Host "resolución: $_" }
        try { Set-Culture es-CO; Set-WinHomeLocation -GeoId 51 } catch { Write-Host "región: $_" }
        # Sin el formulario de inicio de sesión.
        foreach ($clave in 'HKCU:\SOFTWARE\Policies\Microsoft\Microsoft Power BI Desktop', 'HKCU:\SOFTWARE\Microsoft\Microsoft Power BI Desktop',
            'HKLM:\SOFTWARE\Policies\Microsoft\Microsoft Power BI Desktop', 'HKLM:\SOFTWARE\Microsoft\Microsoft Power BI Desktop') {
            New-Item -Path $clave -Force | Out-Null
            New-ItemProperty -Path $clave -Name ShowLeadGenDialog -Value 0 -PropertyType DWord -Force | Out-Null
        }
        Write-Host "pantalla ahora: $([System.Windows.Forms.SystemInformation]::VirtualScreen)"
    }
    'instalar' {
        $direccion = 'https://download.microsoft.com/download/8/8/0/880BCA75-79DD-466A-927D-1ABF1F5454B0/PBIDesktopSetup_x64.exe'
        curl.exe -fsSL --retry 3 -o $Instalador $direccion
        if ($LASTEXITCODE -ne 0) {
            # La página de descarga dice la dirección de hoy.
            $pagina = (Invoke-WebRequest 'https://www.microsoft.com/en-us/download/details.aspx?id=58494').Content
            $direccion = [regex]::Match($pagina, 'https://download\.microsoft\.com/[^"\\]+PBIDesktopSetup_x64\.exe').Value
            Write-Host "dirección de la página: $direccion"
            curl.exe -fsSL --retry 3 -o $Instalador $direccion
            if ($LASTEXITCODE -ne 0) { throw 'no se pudo bajar el instalador' }
        }
        Write-Host "instalador: $([Math]::Round((Get-Item $Instalador).Length / 1MB)) MB"
        Comprobar-Firma $Instalador
        $registro = Join-Path $env:RUNNER_TEMP 'instalar.log'
        $opciones = '-quiet', '-norestart', 'ACCEPT_EULA=1', 'LANGUAGE=es-ES', 'ENABLECXP=0', 'DISABLE_UPDATE_NOTIFICATION=1', 'INSTALLDESKTOPSHORTCUT=0', '-log', $registro
        $proceso = Start-Process $Instalador -ArgumentList $opciones -PassThru
        $null = $proceso.Handle
        $termino = $proceso.WaitForExit(12 * 60 * 1000)
        Write-Host "instalación: $(if ($termino) { "terminó con $($proceso.ExitCode)" } else { 'pasó de doce minutos' })"
        if (-not (Test-Path $Instalado)) {
            Get-Content $registro -Tail 60 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host $_ }
            throw 'Power BI Desktop no quedó instalado'
        }
        Write-Host "Power BI Desktop $((Get-Item $Instalado).VersionInfo.ProductVersion)"
        if (-not (Get-ItemProperty $ClaveWebView -ErrorAction SilentlyContinue).pv) {
            $web = Join-Path $env:RUNNER_TEMP 'MicrosoftEdgeWebview2Setup.exe'
            curl.exe -fsSL --retry 3 -o $web 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
            Comprobar-Firma $web
            Start-Process $web -ArgumentList '/silent', '/install' -Wait
        }
        Write-Host "WebView2: $((Get-ItemProperty $ClaveWebView -ErrorAction SilentlyContinue).pv)"
    }
    'abrir' {
        $parametros = Join-Path $PSScriptRoot 'Prueba.SemanticModel' 'definition' 'expressions.tmdl'
        $antes = [IO.File]::ReadAllText($parametros)
        $despues = $antes.Replace('expression Origen = ""', "expression Origen = `"$Datos`"")
        if ($antes -eq $despues) { throw 'el parámetro Origen no está donde se esperaba' }
        [IO.File]::WriteAllText($parametros, $despues)

        $reloj = [System.Diagnostics.Stopwatch]::StartNew()
        & node $Puente open $Proyecto --timeout 60 2>&1 | Out-String | Write-Host
        $visto = $false
        do {
            Start-Sleep 5
            $instancia = (Leer-Estado).instances | Where-Object serverName | Select-Object -First 1
            if (-not $instancia -and -not $visto -and $reloj.Elapsed.TotalSeconds -gt 120) {
                $visto = $true
                Ver-Ventanas
                Capturar 'a_los_dos_minutos'
            }
        } until ($instancia -or $reloj.Elapsed.TotalMinutes -gt 5)
        $segundos = [Math]::Round($reloj.Elapsed.TotalSeconds)
        $servidor = $instancia.serverName
        $fuente = 'según status'
        if (-not $servidor -and ($puerto = Leer-Puerto)) { $servidor = "localhost:$puerto"; $fuente = 'según el archivo del motor' }
        $idProceso = $instancia.pid ?? (Get-Process PBIDesktop -ErrorAction SilentlyContinue | Select-Object -First 1).Id
        @{ servidor = $servidor; proceso = $idProceso } | ConvertTo-Json | Set-Content $Estado
        & node $Puente status 2>&1 | Out-String | Write-Host
        Capturar 'abierto'
        Responder '1. ¿Abre?' ([bool]$servidor) $(if ($servidor) { "en $segundos segundos, $fuente" } else { "no hubo motor en $segundos segundos" })
    }
    'cargar' {
        $servidor = (Get-Content $Estado -Raw | ConvertFrom-Json).servidor
        if (-not (dotnet --list-sdks | Select-String '^10\.')) {
            $guion = Join-Path $env:RUNNER_TEMP 'dotnet-install.ps1'
            Invoke-WebRequest 'https://dot.net/v1/dotnet-install.ps1' -OutFile $guion
            & $guion -Channel 10.0
        }
        dotnet run (Join-Path $PSScriptRoot 'cargar.cs') -- $servidor (Join-Path $Datos 'filas.txt') 2>&1 | ForEach-Object { Write-Host $_ }
        $bien = $LASTEXITCODE -eq 0
        Start-Sleep 15
        Capturar 'c_cargado_sin_recargar'
        Responder '2. ¿Carga los datos sin un clic?' $bien $(if ($bien) { 'las filas son las del Parquet' } else { 'el registro dice por qué' })
    }
    # Los avisos de bienvenida tapan la página.
    'avisos' {
        Start-Sleep 5
        Oprimir 'Cerrar', 'Close', 'Descartar', 'Entendido' -Veces 6 -Listar
        Capturar 'b_sin_avisos'
    }
    'imagenes' {
        Retratar 'd_sin_recargar'
        # El botón del aviso o el de la cinta: los datos los pide la ventana y no el motor.
        Oprimir 'Actualizar ahora'
        Oprimir 'Actualizar' -Listar
        Start-Sleep 25
        Capturar 'e_actualizado'
        Retratar 'e_actualizado' 2000
    }
    # Qué reescribe Power BI al guardar: de ahí en adelante mandan sus archivos.
    'guardar' {
        Oprimir 'Guardar' -Desde 0
        $cache = Join-Path $PSScriptRoot 'Prueba.SemanticModel' '.pbi' 'cache.abf'
        foreach ($vez in 1..20) { Start-Sleep 2; if (Test-Path $cache) { break } }
        Start-Sleep 5
        Write-Host "datos guardados al lado del proyecto: $(if (Test-Path $cache) { "$((Get-Item $cache).Length) bytes" } else { 'no' })"
        Capturar 'f_guardado'
        git -C $Raiz status --short -- powerbi ':!powerbi/prueba/node_modules'
        git -C $Raiz add --intent-to-add -- powerbi ':!powerbi/prueba/node_modules'
        git -C $Raiz diff --stat -- powerbi
        git -C $Raiz diff -- powerbi ':!*expressions.tmdl' | Select-Object -First 700
    }
    # Con los datos ya guardados, la página se dibuja al abrir, como le pasa a cualquiera.
    'reabrir' {
        Cerrar-Proyecto
        Abrir-Proyecto
        Start-Sleep 12
        Oprimir 'Cerrar', 'Close', 'Descartar', 'Entendido' -Veces 6
        Capturar 'g_reabierto'
        Retratar 'g_reabierto' 2000
        $idProceso = (Get-Content $Estado -Raw | ConvertFrom-Json).proceso
        & node $Puente reload --pid $idProceso --wait-seconds 120 2>&1 | Out-String | Write-Host
        Start-Sleep 20
        Capturar 'h_recargado'
    }
    # ¿Se pueden probar los clics y el teclado? WebView2 deja que Playwright maneje la página:
    # https://playwright.dev/docs/webview2
    'manejar' {
        Cerrar-Proyecto
        $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = '--remote-debugging-port=9222'
        Abrir-Proyecto
        Start-Sleep 12
        New-Item -ItemType Directory -Force (Join-Path $Imagenes 'manejar') | Out-Null
        & node (Join-Path $PSScriptRoot 'manejar.mjs') (Join-Path $Imagenes 'manejar') 2>&1 | ForEach-Object { Write-Host $_ }
        $bien = $LASTEXITCODE -eq 0
        Get-ChildItem (Join-Path $Imagenes 'manejar') -Filter *.png | ForEach-Object { Escribir-Archivo $_.FullName }
        Capturar 'i_manejado'
        Responder '4. ¿Se dejan probar los clics y el teclado?' $bien $(if ($bien) { 'Playwright maneja la página' } else { 'el registro dice por qué' })
    }
    'mirar' {
        Get-Process PBIDesktop, msmdsrv, msedgewebview2 -ErrorAction SilentlyContinue |
            Group-Object ProcessName | ForEach-Object { Write-Host "proceso: $($_.Name) × $($_.Count)" }
        Ver-Ventanas
        Capturar 'final'
        Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Level = 1, 2; StartTime = (Get-Date).AddMinutes(-30) } -MaxEvents 8 -ErrorAction SilentlyContinue |
            ForEach-Object { Write-Host "evento: $($_.ProviderName): $($_.Message)" }
    }
}
exit 0
