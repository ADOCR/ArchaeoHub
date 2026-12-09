param(
    [string]$QtRoot=$env:QT_ROOT,
    [string]$PythonExe='',
    [string]$StagingDirectory='',
    [string]$GdalBinDirectory='',
    [string]$GdalDataDirectory='',
    [string]$GdalLibrary='gdal313.dll',
    [string]$CompilerRuntimeDirectory=(Join-Path $env:WINDIR 'System32')
)
$ErrorActionPreference='Stop'
$hubRoot=Split-Path -Parent $PSScriptRoot
$configPath=Join-Path $hubRoot '.local\build-environment.json'
if(Test-Path -LiteralPath $configPath){$config=Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json;if(-not $QtRoot){$QtRoot=$config.qtRoot};if(-not $PythonExe){$PythonExe=$config.python}}
if(-not $QtRoot -or -not $PythonExe){throw 'Pass QtRoot and a development Python with pefile.'}
if(-not $StagingDirectory){$StagingDirectory=Join-Path $hubRoot 'dist\ArchaeoHub'}
$qtToolBin=if(Test-Path -LiteralPath (Join-Path $QtRoot 'lib\qt6\bin\windeployqt.exe')){Join-Path $QtRoot 'lib\qt6\bin'}else{Join-Path $QtRoot 'bin'}
$qmlSource=if(Test-Path -LiteralPath (Join-Path $QtRoot 'lib\qt6\qml')){Join-Path $QtRoot 'lib\qt6\qml'}else{Join-Path $QtRoot 'qml'}
$pluginSource=if(Test-Path -LiteralPath (Join-Path $QtRoot 'lib\qt6\plugins')){Join-Path $QtRoot 'lib\qt6\plugins'}else{Join-Path $QtRoot 'plugins'}
$qtTools=Join-Path $hubRoot '.local\qt-tools'
New-Item -ItemType Directory -Path $qtTools,$StagingDirectory -Force | Out-Null
foreach($tool in @('windeployqt.exe','qtpaths.exe')){Copy-Item -LiteralPath (Join-Path $qtToolBin $tool) -Destination $qtTools -Force}
$relativeBinaries=[IO.Path]::GetRelativePath($QtRoot,$qtToolBin).Replace('\','/')
$relativeQml=[IO.Path]::GetRelativePath($QtRoot,$qmlSource).Replace('\','/')
$relativePlugins=[IO.Path]::GetRelativePath($QtRoot,$pluginSource).Replace('\','/')
@"
[Paths]
Prefix=$($QtRoot.Replace('\','/'))
HostPrefix=$($QtRoot.Replace('\','/'))
HostBinaries=$relativeBinaries
Binaries=$relativeBinaries
QmlImports=$relativeQml
Plugins=$relativePlugins
Libraries=lib
"@ | Set-Content -LiteralPath (Join-Path $qtTools 'qt.conf') -Encoding ascii
$env:PATH=$qtToolBin+';'+(Join-Path $QtRoot 'bin')+';'+$env:PATH
Copy-Item -LiteralPath (Join-Path $hubRoot 'build\ArchaeoHub.exe') -Destination $StagingDirectory -Force
Copy-Item -LiteralPath (Join-Path $hubRoot 'build\ArchaeoWorkspace.exe') -Destination $StagingDirectory -Force
Copy-Item -LiteralPath (Join-Path $hubRoot 'build\CoordinateWorker.exe') -Destination $StagingDirectory -Force
foreach($module in @('catalog','coordinates','transcription','documents','inventory')){
    $engine=Join-Path $hubRoot ('build\modules\'+$module+'\engine')
    if(-not(Test-Path -LiteralPath $engine -PathType Container)){throw "Build module engine first: $module"}
    $moduleTarget=Join-Path $StagingDirectory ('modules\'+$module)
    New-Item -ItemType Directory -Path $moduleTarget -Force | Out-Null
    Copy-Item -LiteralPath $engine -Destination $moduleTarget -Recurse -Force
}
$spreadsheetEngine=Join-Path $hubRoot 'build\modules\coordinates\spreadsheets'
if(-not(Test-Path -LiteralPath $spreadsheetEngine)){throw 'Build the spreadsheet engine first.'}
Copy-Item -LiteralPath $spreadsheetEngine -Destination (Join-Path $StagingDirectory 'modules\coordinates') -Recurse -Force
& (Join-Path $qtTools 'windeployqt.exe') --qtpaths (Join-Path $qtTools 'qtpaths.exe') --release --no-translations --compiler-runtime --no-quick-import --skip-plugin-types sqldrivers --dir $StagingDirectory (Join-Path $StagingDirectory 'ArchaeoHub.exe')
if($LASTEXITCODE -ne 0){throw 'Qt deployment failed.'}
& (Join-Path $qtTools 'windeployqt.exe') --qtpaths (Join-Path $qtTools 'qtpaths.exe') --release --no-translations --compiler-runtime --no-quick-import --skip-plugin-types sqldrivers --dir $StagingDirectory (Join-Path $StagingDirectory 'ArchaeoWorkspace.exe')
if($LASTEXITCODE -ne 0){throw 'Qt Widgets deployment failed.'}
$qmlTarget=Join-Path $StagingDirectory 'qml'
function Copy-QmlModule([string]$RelativePath,[switch]$OnlyRootFiles){
    $source=Join-Path $qmlSource $RelativePath;$target=Join-Path $qmlTarget $RelativePath
    if(-not(Test-Path -LiteralPath $source)){return}
    New-Item -ItemType Directory -Path $target -Force | Out-Null
    Get-ChildItem -LiteralPath $source -File -Recurse:(-not $OnlyRootFiles) | ForEach-Object {
        # El SDK trae cada plugin dos veces: la copia de depuración (xxxd.dll junto a xxx.dll) no se distribuye.
        if($_.Extension -eq '.pdb'){return}
        if($_.Extension -eq '.dll' -and $_.BaseName.EndsWith('d') -and (Test-Path -LiteralPath (Join-Path $_.DirectoryName ($_.BaseName.Substring(0,$_.BaseName.Length-1)+'.dll')))){return}
        $destination=Join-Path $target ([IO.Path]::GetRelativePath($source,$_.FullName))
        New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Force
    }
}
Copy-QmlModule 'QtQuick' -OnlyRootFiles
Copy-QmlModule 'QtQuick\Controls' -OnlyRootFiles
foreach($module in @('QtQml','QtCore','QtQuick\Controls\Basic','QtQuick\Controls\impl','QtQuick\Templates','QtQuick\Layouts','QtQuick\Window','QtQuick\Dialogs','QtQuick\Effects','QtQuick\NativeStyle','Qt\labs\folderlistmodel','Qt\labs\settings')){Copy-QmlModule $module}
foreach($plugin in @('platforms\qwindows.dll','platforms\qoffscreen.dll','imageformats\qico.dll','imageformats\qjpeg.dll')){
    $target=Join-Path $StagingDirectory $plugin
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $pluginSource $plugin) -Destination $target -Force
}
$sqlTarget=Join-Path $StagingDirectory 'sqldrivers';New-Item -ItemType Directory -Path $sqlTarget -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $pluginSource 'sqldrivers\qsqlite.dll') -Destination $sqlTarget -Force
@'
[Paths]
Prefix=.
Plugins=.
QmlImports=qml
'@ | Set-Content -LiteralPath (Join-Path $StagingDirectory 'qt.conf') -Encoding ascii
& $PythonExe (Join-Path $PSScriptRoot 'copy_pe_dependencies.py') $StagingDirectory (Join-Path $QtRoot 'bin') $qtToolBin $config.projBinPath --exclude-tree modules
if($LASTEXITCODE -ne 0){throw 'Dependency resolution failed.'}
if($GdalBinDirectory){
    $gisArguments=@((Join-Path $PSScriptRoot 'stage_gis_engine.py'),'--bin',$GdalBinDirectory,'--destination',(Join-Path $StagingDirectory 'modules\gis\engine'),'--library',$GdalLibrary)
    if($GdalDataDirectory){$gisArguments+=@('--data',$GdalDataDirectory)}
    & $PythonExe @gisArguments
    if($LASTEXITCODE -ne 0){throw 'GDAL deployment failed.'}
}
# Usar el CRT de los ejecutables nativos en los dos directorios donde Windows lo carga.
$transcriptionTarget=Join-Path $StagingDirectory 'modules\transcription\engine'
$requiredRuntime=@('vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll')
foreach($name in $requiredRuntime){
    if(-not(Test-Path -LiteralPath (Join-Path $CompilerRuntimeDirectory $name) -PathType Leaf)){
        throw "Falta el runtime MSVC: $name"
    }
}
$optionalRuntime=@('msvcp140_1.dll','msvcp140_2.dll','msvcp140_atomic_wait.dll','msvcp140_codecvt_ids.dll','concrt140.dll','vcomp140.dll')
foreach($name in ($requiredRuntime + $optionalRuntime)){
    $runtimeSource=Join-Path $CompilerRuntimeDirectory $name
    if(Test-Path -LiteralPath $runtimeSource -PathType Leaf){
        foreach($target in @($StagingDirectory,$transcriptionTarget)){
            Copy-Item -LiteralPath $runtimeSource -Destination $target -Force
        }
    }
}
$translationSource=Join-Path $QtRoot 'translations\qtbase_es.qm'
if(-not(Test-Path -LiteralPath $translationSource)){$translationSource=Join-Path $QtRoot 'lib\qt6\translations\qtbase_es.qm'}
if(Test-Path -LiteralPath $translationSource){
    $translationTarget=Join-Path $StagingDirectory 'translations'; New-Item -ItemType Directory -Path $translationTarget -Force | Out-Null
    Copy-Item -LiteralPath $translationSource -Destination $translationTarget -Force
}
$docsTarget=Join-Path $StagingDirectory 'docs';New-Item -ItemType Directory -Path $docsTarget -Force | Out-Null
foreach($name in @('README.md','ARCHITECTURE.md','MODULES.md','BUILDING.md','DESIGN.md','LICENSE','CONTRIBUTING.md','SECURITY.md')){
    Copy-Item -LiteralPath (Join-Path $hubRoot $name) -Destination $StagingDirectory -Force
    $oldCopy=Join-Path $docsTarget $name
    if(Test-Path -LiteralPath $oldCopy -PathType Leaf){Remove-Item -LiteralPath $oldCopy}
}
foreach($name in @('MIGRATION_PLAN.md','AUDIT.md','DATABASE.md','COORDINATE_MODULE_PLAN.md','CRS_REVIEW.md','SOURCES.md','VALIDATION.md','CATALOG_PARITY_REVIEW.md','INVENTORY.md','INVENTORY_FORMS.md','MATERIAL_INTAKE_TEMPLATE.md','SPECIALIZED_INTAKE_TEMPLATES.md','DOCUMENT_LIBRARY.md','PDF_WORKBENCH.md','TESTING.md','PUBLISHING.md','ARCHAEOLOGY_CONTRACTS.md','ARCHAEOLOGY_DATA.md','ARCHAEOLOGY_GIS.md','ARCHAEOLOGY_MEDIA.md','ARCHAEOLOGY_TASKS.md','GUIA_ARQUEOLOGICA.md','ARCHAEOLOGY_REVIEW.md','ENTREGA_0.7.0.md')){
    $source=Join-Path (Join-Path $hubRoot 'docs') $name
    if(Test-Path -LiteralPath $source){Copy-Item -LiteralPath $source -Destination $docsTarget -Force}
}
$templateTarget=Join-Path $StagingDirectory 'templates';New-Item -ItemType Directory -Path $templateTarget -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $hubRoot 'resources\form-templates\material-intake.json') -Destination (Join-Path $templateTarget 'Ingreso_material_fragmentario.json') -Force
foreach($name in @('artefactos','humanos','fauna','botanica','carbon')){
    Copy-Item -LiteralPath (Join-Path $hubRoot "resources\form-templates\$name-intake.json") -Destination (Join-Path $templateTarget "Ingreso_$name.json") -Force
}
$engineeringTarget=Join-Path $docsTarget 'engineering'
New-Item -ItemType Directory -Path (Join-Path $engineeringTarget 'references') -Force | Out-Null
$engineeringSource=Join-Path $hubRoot 'docs\engineering\SKILL.md'
if(Test-Path -LiteralPath $engineeringSource){Copy-Item -LiteralPath $engineeringSource -Destination $engineeringTarget -Force}
$verificationSource=Join-Path $hubRoot 'docs\engineering\references\VERIFICATION.md'
if(Test-Path -LiteralPath $verificationSource){Copy-Item -LiteralPath $verificationSource -Destination (Join-Path $engineeringTarget 'references') -Force}
Copy-Item -LiteralPath (Join-Path $hubRoot 'THIRD_PARTY.md') -Destination $StagingDirectory -Force
# Conservar el aviso original del runtime junto a las atribuciones de esta distribución.
Copy-Item -LiteralPath (Join-Path $hubRoot 'build\modules\transcription\engine\THIRD_PARTY.md') -Destination (Join-Path $transcriptionTarget 'THIRD_PARTY.runtime-history.md') -Force
Copy-Item -LiteralPath (Join-Path $hubRoot 'THIRD_PARTY.md') -Destination $transcriptionTarget -Force
$licenseSource=Join-Path $hubRoot 'resources\licenses'
if(Test-Path -LiteralPath $licenseSource){
    $licenseTarget=Join-Path $StagingDirectory 'licenses';New-Item -ItemType Directory -Path $licenseTarget -Force | Out-Null
    Get-ChildItem -LiteralPath $licenseSource | ForEach-Object {Copy-Item -LiteralPath $_.FullName -Destination $licenseTarget -Recurse -Force}
}
$gisNotice=if(Test-Path -LiteralPath (Join-Path $StagingDirectory 'modules\gis\engine\runtime-manifest.json') -PathType Leaf){
    $notice='El inventario del runtime GDAL/OGR está en modules/gis/engine/runtime-manifest.json.'
    if(Test-Path -LiteralPath (Join-Path $StagingDirectory 'modules\gis\engine\data\LICENSE.TXT') -PathType Leaf){
        $notice+=' La licencia de sus datos está en modules/gis/engine/data/LICENSE.TXT.'
    }
    $notice
}else{
    'Este paquete no incluye el runtime GDAL/OGR opcional.'
}
$installationNotices=@"
AVISOS DE INSTALACIÓN DE ARCHAEOHUB

La licencia MIT siguiente cubre el código propio. Las dependencias distribuidas
conservan sus condiciones y textos legales originales.
La aceptación de esta pantalla confirma la lectura de estos avisos. Cada componente
conserva su licencia y sus obligaciones de redistribución.

Los textos originales se conservan en LICENSE, THIRD_PARTY.md, licenses/,
modules/documents/engine/reading/licenses/ y modules/transcription/engine/licenses/.
Las fuentes de Antiword están en modules/documents/engine/reading/antiword/corresponding-source.zip.
Las atribuciones del runtime de transcripción están en modules/transcription/engine/THIRD_PARTY.runtime-history.md
y las de esta distribución en modules/transcription/engine/THIRD_PARTY.md.
$gisNotice
No se incluyen pesos grandes de IA.

LICENCIA ORIGINAL DEL CÓDIGO PROPIO

$(Get-Content -LiteralPath (Join-Path $hubRoot 'LICENSE') -Raw -Encoding utf8)

ATRIBUCIONES Y CONDICIONES DE TERCEROS

$(Get-Content -LiteralPath (Join-Path $hubRoot 'THIRD_PARTY.md') -Raw -Encoding utf8)
"@
# UTF-8 con BOM en ambas versiones: «utf8BOM» no existe en Windows PowerShell 5.1, donde «utf8» ya lo incluye.
$noticeEncoding=if($PSVersionTable.PSVersion.Major -ge 6){'utf8BOM'}else{'utf8'}
$installationNotices | Set-Content -LiteralPath (Join-Path $StagingDirectory 'INSTALLATION_NOTICES.txt') -Encoding $noticeEncoding
Write-Output "Staged Hub: $StagingDirectory"
