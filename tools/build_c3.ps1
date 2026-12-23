param([int]$Jobs = 8)
# Build only. Never run a generic PlatformIO upload on this dual-app board.
$ErrorActionPreference = 'Stop'
$gauge = Split-Path $PSScriptRoot -Parent
$kit = Join-Path $env:LOCALAPPDATA 'TT8S'
$source = Join-Path $gauge 'firmware\tt8s-c3'
$stage = Join-Path $kit 'c3-ota'
$project = Join-Path $stage 'srcroot'
$out = Join-Path $gauge 'build\c3-ota'
$pio = Join-Path $kit 'env\Scripts\pio.exe'
if (!(Test-Path -LiteralPath $pio)) { throw "Missing local build environment at $pio" }
$env:PLATFORMIO_CORE_DIR = Join-Path $kit 'pio'
$env:PLATFORMIO_BUILD_DIR = Join-Path $stage 'obj'
$env:PLATFORMIO_LIBDEPS_DIR = Join-Path $stage 'deps'
New-Item -ItemType Directory -Path $project,$out -Force | Out-Null
# ESP-IDF requires a project path without spaces. Copy source only, never private keys.
foreach ($name in 'CMakeLists.txt','platformio.ini','partitions.csv','sdkconfig.defaults') {
    Copy-Item -LiteralPath (Join-Path $source $name) -Destination $project -Force
}
Copy-Item -LiteralPath (Join-Path $source 'src') -Destination $project -Recurse -Force
& $pio run --project-dir $project -e tt8s-c3 -j $Jobs
if ($LASTEXITCODE -ne 0) { throw "PlatformIO build failed" }
$binary = Join-Path $env:PLATFORMIO_BUILD_DIR 'tt8s-c3\firmware.bin'
if ((Get-Item -LiteralPath $binary).Length -gt 0x140000) { throw "C3 slot too small" }
$target = Join-Path $out 'tt8s-c3.bin'
Copy-Item -LiteralPath $binary -Destination $target -Force
Get-FileHash -LiteralPath $target | Format-List
