# Abre el tablero en Power BI Desktop, en una máquina Windows de GitHub, le carga los datos inventados,
# le pide sus cifras y saca una imagen de cada página. Lo usa .github/workflows/power_bi.yml, un paso a la vez.
# Nunca con datos reales: el registro y los archivos de un repositorio público los ve cualquiera.
param(
    [Parameter(Mandatory)]
    [ValidateSet('preparar', 'instalar', 'abrir', 'cargar', 'consultar', 'retratar', 'guardar', 'mirar')]
    [string]$Paso
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()

$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..' '..')).Path
$Datos = Join-Path $Raiz 'datos'
$Imagenes = Join-Path $Raiz 'imagenes'
$Proyecto = Join-Path $Raiz 'powerbi' 'Radar.pbip'
$Modelo = Join-Path $Raiz 'powerbi' 'Radar.SemanticModel'
$Parametros = Join-Path $Modelo 'definition' 'expressions.tmdl'
$Cifras = Join-Path $Raiz 'cifras'
$Puente = Join-Path $PSScriptRoot 'node_modules' '@microsoft' 'powerbi-desktop-bridge-cli' 'dist' 'cli.js'
$Estado = Join-Path $env:RUNNER_TEMP 'estado.json'
$Instalador = Join-Path $env:RUNNER_TEMP 'PBIDesktopSetup_x64.exe'
$Instalado = Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop' 'bin' 'PBIDesktop.exe'

# Lo que sale de aquí también va al registro, en base64, para verlo sin descargar nada.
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

# La pantalla entera, con los avisos y las ventanas que la herramienta de Microsoft no muestra.
function Capturar-Pantalla([string]$Nombre) {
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
}

# Lee la ventana de Power BI como la leería un lector de pantalla. Aparte, por si se demora.
function Leer-Ventana([scriptblock]$Que, [object[]]$Con) {
    $trabajo = Start-ThreadJob -ArgumentList $Que, $Con {
        param($Que, $Con)
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
        $elemento = [System.Windows.Automation.AutomationElement]
        $hijos = [System.Windows.Automation.TreeScope]::Children
        $todo = [System.Windows.Automation.Condition]::TrueCondition
        $ventana = $elemento::RootElement.FindAll($hijos, $todo) | Where-Object {
            (Get-Process -Id $_.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName -eq 'PBIDesktop'
        } | Select-Object -First 1
        if (-not $ventana) { 'no hay ventana de Power BI'; return }
        & ([scriptblock]::Create($Que)) $ventana @Con
    }
    $null = Wait-Job $trabajo -Timeout 90
    Receive-Job $trabajo -ErrorAction Continue | ForEach-Object { Write-Host $_ }
    if ($trabajo.State -eq 'Running') { Write-Host 'la ventana tardó más de un minuto y medio en responder' }
}

# Oprime los botones que se llamen así, sin repetir ninguno. Los de la barra de título quedan por
# fuera (Y < 45), salvo que se pidan: ahí «Cerrar» es cerrar el programa.
function Oprimir([string[]]$Nombres, [int]$Desde = 45, [int]$Veces = 1) {
    Leer-Ventana -Con $Nombres, $Desde, $Veces -Que {
        param($ventana, $nombres, $desde, $veces)
        $deBoton = [System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::Button)
        $oprimidos = @()
        foreach ($vez in 1..$veces) {
            $este = $ventana.FindAll([System.Windows.Automation.TreeScope]::Descendants, $deBoton) | Where-Object {
                $_.Current.Name -in $nombres -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen -and
                $_.Current.BoundingRectangle.Y -ge $desde -and "$($_.Current.BoundingRectangle)" -notin $oprimidos
            } | Select-Object -First 1
            if (-not $este) { break }
            $oprimidos += "$($este.Current.BoundingRectangle)"
            $este.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            Start-Sleep -Milliseconds 1500
        }
        "oprimió $($oprimidos.Count) de «$($nombres -join '», «')»"
    }
}

function Comprobar-Firma([string]$Ruta) {
    $firma = Get-AuthenticodeSignature $Ruta
    if ($firma.Status -ne 'Valid' -or $firma.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
        throw "$(Split-Path -Leaf $Ruta) no trae la firma de Microsoft: $($firma.Status)"
    }
}

switch ($Paso) {
    'preparar' {
        try { Set-DisplayResolution -Width 1920 -Height 1080 -Force } catch { Write-Host "resolución: $_" }
        Set-Culture es-CO
        Set-WinHomeLocation -GeoId 51
        # Sin el formulario que pide una cuenta al abrir:
        # https://learn.microsoft.com/en-us/power-bi/enterprise/desktop-admin-sign-in-form
        foreach ($rama in 'HKCU:', 'HKLM:') {
            foreach ($clave in 'SOFTWARE\Policies\Microsoft', 'SOFTWARE\Microsoft') {
                $ruta = "$rama\$clave\Microsoft Power BI Desktop"
                New-Item -Path $ruta -Force | Out-Null
                New-ItemProperty -Path $ruta -Name ShowLeadGenDialog -Value 0 -PropertyType DWord -Force | Out-Null
            }
        }
    }
    'instalar' {
        $direccion = 'https://download.microsoft.com/download/8/8/0/880BCA75-79DD-466A-927D-1ABF1F5454B0/PBIDesktopSetup_x64.exe'
        curl.exe -fsSL --retry 3 -o $Instalador $direccion
        if ($LASTEXITCODE -ne 0) { throw 'no se pudo bajar el instalador de Power BI Desktop' }
        Comprobar-Firma $Instalador
        $registro = Join-Path $env:RUNNER_TEMP 'instalar.log'
        $proceso = Start-Process $Instalador -PassThru -ArgumentList @(
            '-quiet', '-norestart', 'ACCEPT_EULA=1', 'LANGUAGE=es-ES', 'ENABLECXP=0',
            'DISABLE_UPDATE_NOTIFICATION=1', 'INSTALLDESKTOPSHORTCUT=0', '-log', $registro)
        $termino = $proceso.WaitForExit(12 * 60 * 1000)
        if (-not $termino -or -not (Test-Path $Instalado)) {
            Get-Content $registro -Tail 60 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host $_ }
            throw 'Power BI Desktop no quedó instalado'
        }
        Write-Host "Power BI Desktop $((Get-Item $Instalado).VersionInfo.ProductVersion)"
    }
    'abrir' {
        # Solo en esta copia: el proyecto del repositorio lee el release.
        $antes = [IO.File]::ReadAllText($Parametros)
        $despues = $antes.Replace('expression Origen = "release"', "expression Origen = `"$Datos`"")
        if ($antes -eq $despues) { throw 'el parámetro Origen no está donde se esperaba' }
        [IO.File]::WriteAllText($Parametros, $despues)

        $reloj = [System.Diagnostics.Stopwatch]::StartNew()
        & node $Puente open $Proyecto --timeout 60 2>&1 | Out-String | Write-Host
        do {
            Start-Sleep 3
            $texto = & node $Puente status 2>$null | Out-String
            $abierto = try { ($texto | ConvertFrom-Json).instances | Where-Object serverName | Select-Object -First 1 } catch { $null }
        } until ($abierto -or $reloj.Elapsed.TotalMinutes -gt 5)
        if (-not $abierto) { throw "Power BI no abrió el tablero en cinco minutos: $texto" }
        @{ servidor = $abierto.serverName; proceso = $abierto.pid } | ConvertTo-Json | Set-Content $Estado
        Write-Host "abierto en $([Math]::Round($reloj.Elapsed.TotalSeconds)) segundos"
    }
    'cargar' {
        $servidor = (Get-Content $Estado -Raw | ConvertFrom-Json).servidor
        dotnet run (Join-Path $PSScriptRoot 'cargar.cs') -- $servidor (Join-Path $Datos 'filas.txt') 2>&1 | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -ne 0) { throw 'el modelo no cargó bien los datos' }
    }
    # Las mismas cifras que calcula `radar.tablero`. Las compara el job que sigue.
    'consultar' {
        $servidor = (Get-Content $Estado -Raw | ConvertFrom-Json).servidor
        New-Item -ItemType Directory -Force $Cifras | Out-Null
        $leidas = Join-Path $Cifras 'leidas.csv'
        dotnet run (Join-Path $PSScriptRoot 'consultar.cs') -- $servidor (Join-Path $Modelo 'DAXQueries' 'cifras.dax') $leidas 2>&1 | ForEach-Object { Write-Host $_ }
        $fallo = $LASTEXITCODE -ne 0
        if (Test-Path $leidas) {
            $junto = Join-Path $env:RUNNER_TEMP 'leidas.zip'
            Compress-Archive $leidas $junto -Force
            Escribir-Archivo $junto
        }
        if ($fallo) { throw 'Power BI no pudo con alguna medida' }
    }
    # Los avisos de bienvenida tapan la página, y salen después de cargar. Aquí no se usa `reload`: con
    # los datos recién traídos deja en blanco las tarjetas y las tablas.
    'retratar' {
        Start-Sleep 10
        Oprimir 'Close', 'Cerrar', 'Descartar', 'Entendido' -Veces 8
        $proceso = (Get-Content $Estado -Raw | ConvertFrom-Json).proceso
        & node $Puente screenshot-all --pid $proceso --output-dir $Imagenes --scale 1 --settle 8000 --wait-seconds 120 2>&1 | Out-String | Write-Host
        $fotos = Get-ChildItem $Imagenes -Filter *.png -ErrorAction SilentlyContinue
        $paginas = Get-ChildItem (Join-Path $Raiz 'powerbi' 'Radar.Report' 'definition' 'pages') -Directory
        $fotos | ForEach-Object { Escribir-Archivo $_.FullName }
        if (@($fotos).Count -ne @($paginas).Count) { throw "salieron $(@($fotos).Count) imágenes de $(@($paginas).Count) páginas" }
    }
    # Qué reescribe Power BI al guardar. Solo se mira: en esta máquina no se hace ningún commit.
    'guardar' {
        Oprimir 'Guardar' -Desde 0
        Start-Sleep 15
        git -C $Raiz add --intent-to-add -- powerbi
        git -C $Raiz diff --stat -- powerbi 2>$null
        git -C $Raiz diff -U0 --ignore-blank-lines -- powerbi 2>$null |
            Where-Object { $_ -match '^[+-]' -and $_ -notmatch 'lineageTag' } | Select-Object -First 400
    }
    # Si algo falló: qué hay en la ventana, la pantalla entera y los errores de Windows.
    'mirar' {
        Leer-Ventana -Que {
            param($ventana)
            $ventana.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition) |
                Where-Object { $_.Current.Name } | Select-Object -First 200 |
                ForEach-Object { "$($_.Current.ControlType.ProgrammaticName -replace '^ControlType\.') · $($_.Current.Name)" }
        }
        Capturar-Pantalla 'pantalla'
        Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Level = 1, 2; StartTime = (Get-Date).AddMinutes(-30) } -MaxEvents 8 -ErrorAction SilentlyContinue |
            ForEach-Object { Write-Host "$($_.ProviderName): $($_.Message)" }
    }
}
exit 0
