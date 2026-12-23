# Host-only tests using local Zig, the pinned display code and ESP-IDF cJSON.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
try {
    $zig = '.venv/Lib/site-packages/ziglang/zig.exe'
    $out = 'build/engine-tests'
    New-Item -ItemType Directory -Path $out -Force | Out-Null
    $json = Join-Path $env:LOCALAPPDATA 'TT8S/s3-pio/packages/framework-espidf/components/json/cJSON'
    $main = 'vendor/skygauge/main'
    $vp = "$main/vehicle"
    $c3 = 'firmware/tt8s-c3'
    foreach ($suite in 'can_transport','elm') {
        & $zig cc -std=c++17 -Wall -Wextra -Werror -I "$c3/tests/mock" "$c3/tests/${suite}_test.cpp" "$c3/src/$suite.cpp" -o "$out/$suite.exe"
        if ($LASTEXITCODE) { throw "$suite test build failed" }
        & "$out/$suite.exe"
        if ($LASTEXITCODE) { throw "$suite test failed" }
    }
    $inputs = @("$json/cJSON.c","$main/app_obd_dsp/signal_registry.c","$vp/vp_engine.c",
        "$vp/vp_validate.c","$vp/vp_common.c","$vp/vp_compile.c","$vp/vp_defaults.c",
        "$vp/vp_builtin_generic.c","$vp/vp_rpn.c","$vp/vp_rpn_json.c",
        "$c3/src/elm.cpp","$c3/src/can_transport.cpp","tests/ea888_engine.cpp")
    & $zig cc -I "$c3/src" -I "$c3/tests/mock" -I $vp -I $main -I $json @inputs -o "$out/engine.exe"
    if ($LASTEXITCODE) { throw "Engine test build failed" }
    & "$out/engine.exe"
    if ($LASTEXITCODE) { throw "Engine test failed" }
} finally {
    Pop-Location
}
