param(
    [Parameter(Mandatory=$true)][string]$PayloadDirectory,
    [string]$CompilerPath='',
    [string]$OutputDirectory='',
    [string]$Version=''
)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$payload=(Resolve-Path -LiteralPath $PayloadDirectory).Path
if(-not $Version){
    $cmakeText=Get-Content -LiteralPath (Join-Path $projectRoot 'CMakeLists.txt') -Raw
    if($cmakeText -match 'project\(ArchaeologyWorkbench VERSION (\d+\.\d+\.\d+)'){$Version=$Matches[1]}
    else{throw 'No se pudo leer la versión de CMakeLists.txt.'}
}
if($Version -notmatch '^\d+\.\d+\.\d+$'){throw 'La versión debe tener formato mayor.menor.parche.'}
if(-not $OutputDirectory){$OutputDirectory=Join-Path $projectRoot 'dist'}
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(-not $CompilerPath){
    $candidates=@(
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
        (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'),
        (Join-Path $projectRoot '.local\inno-compiler\ISCC.exe')
    )
    $CompilerPath=$candidates | Where-Object {Test-Path -LiteralPath $_ -PathType Leaf} | Select-Object -First 1
}
if(-not $CompilerPath -or -not(Test-Path -LiteralPath $CompilerPath -PathType Leaf)){
    throw 'No se encontró ISCC.exe de Inno Setup 6. Pasa -CompilerPath. Este script no descarga ni instala el compilador.'
}
foreach($required in @('ArchaeoHub.exe','ArchaeoWorkspace.exe','LICENSE','THIRD_PARTY.md','INSTALLATION_NOTICES.txt','qt.conf','platforms\qwindows.dll','sqldrivers\qsqlite.dll')){
    if(-not(Test-Path -LiteralPath (Join-Path $payload $required) -PathType Leaf)){throw "Falta un archivo de distribución requerido: $required"}
}
$payloadRoot=$payload.TrimEnd('\','/')+[IO.Path]::DirectorySeparatorChar
$files=Get-ChildItem -LiteralPath $payload -Recurse -File
foreach($file in $files){
    if(($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0){throw "No se admiten enlaces en la distribución: $($file.FullName)"}
    if(-not $file.FullName.StartsWith($payloadRoot,[StringComparison]::OrdinalIgnoreCase)){throw 'Un archivo está fuera de la distribución seleccionada.'}
    $relativePath=[IO.Path]::GetRelativePath($payload,$file.FullName).Replace('\','/')
    $isProjResource=$relativePath -ieq 'modules/coordinates/engine/data/proj.db'
    if(-not $isProjResource -and ($file.Extension -match '^\.(sqlite|db|ahinv|pdb|pyc|gguf|ggml|onnx)$' -or $file.Name -match '\.sqlite-(wal|shm)$')){
        throw "La distribución contiene datos de proyecto, desarrollo o modelos: $($file.Name)"
    }
}
foreach($directory in Get-ChildItem -LiteralPath $payload -Recurse -Directory){
    if(($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0){throw "No se admiten directorios enlazados: $($directory.FullName)"}
}
New-Item -ItemType Directory -Path $output -Force | Out-Null
$packageName="ArchaeoHub-$Version-Inno-Setup-x64"
& $CompilerPath '/Qp' "/DPayloadDir=$payload" "/DPackageOutputDir=$output" "/DPackageVersion=$Version" "/DPackageName=$packageName" (Join-Path $projectRoot 'packaging\windows\archaeohub.iss')
if($LASTEXITCODE -ne 0){throw "La compilación de Inno Setup terminó con código $LASTEXITCODE."}
$installer=Join-Path $output ($packageName+'.exe')
if(-not(Test-Path -LiteralPath $installer -PathType Leaf)){throw 'Inno Setup no produjo el instalador esperado.'}
$hash=(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $([IO.Path]::GetFileName($installer))" | Set-Content -LiteralPath ($installer+'.sha256') -Encoding ascii
$manifest=[ordered]@{version=$Version;installer=$installer;sha256=$hash;compiler=(Resolve-Path -LiteralPath $CompilerPath).Path;payload=$payload;files=$files.Count;installationTested=$false}
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $output ($packageName+'.json')) -Encoding utf8
Write-Output "Instalador generado: $installer"
