$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot

function Resolve-PythonRuntime {
    $candidates = @(
        (Join-Path $repoRoot '.venv\Scripts\python.exe'),
        (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
    )

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            return $candidate
        }
    }

    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        return $pythonCommand.Source
    }

    throw 'No suitable Python runtime was found. Install the Python test dependencies or create .venv.'
}

function Invoke-CountedTests {
    param(
        [Parameter(Mandatory)] [string] $Label,
        [Parameter(Mandatory)] [string] $Executable,
        [Parameter(Mandatory)] [string[]] $Arguments,
        [Parameter(Mandatory)] [string] $CountPattern,
        [Parameter(Mandatory)] [int] $ExpectedCount
    )

    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & $Executable @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $previousErrorActionPreference
    $outputText = $output -join [Environment]::NewLine
    # Interactive terminals add ANSI colour sequences inside Vitest's summary.
    # Remove them before matching counts so the runner behaves consistently
    # both in a terminal and in captured/CI output.
    $plainOutputText = [regex]::Replace($outputText, "`e\[[0-?]*[ -/]*[@-~]", '')

    if ($exitCode -ne 0) {
        $output | ForEach-Object { Write-Host $_ }
        throw "$Label failed with exit code $exitCode."
    }

    $matches = [regex]::Matches($plainOutputText, $CountPattern)
    if ($matches.Count -eq 0) {
        $output | ForEach-Object { Write-Host $_ }
        throw "Could not read the test count for $Label."
    }

    $actualCount = [int] $matches[$matches.Count - 1].Groups[1].Value
    if ($actualCount -ne $ExpectedCount) {
        $output | ForEach-Object { Write-Host $_ }
        throw "$Label reported $actualCount tests; expected $ExpectedCount."
    }

    return $actualCount
}

function Invoke-VitestAcceptanceTests {
    param(
        [Parameter(Mandatory)] [string] $RepositoryRoot,
        [Parameter(Mandatory)] [int] $ExpectedCount
    )

    $vitestExecutable = Join-Path $RepositoryRoot 'node_modules\.bin\vitest.cmd'
    $reportPath = Join-Path $RepositoryRoot ("test-results\vitest-acceptance-{0}.json" -f $PID)

    try {
        $previousErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $output = & $vitestExecutable 'run' 'tests/acceptance' '--reporter=json' "--outputFile=$reportPath" 2>&1
        $exitCode = $LASTEXITCODE
        $ErrorActionPreference = $previousErrorActionPreference

        if ($exitCode -ne 0) {
            $output | ForEach-Object { Write-Host $_ }
            throw "Acceptance UI failed with exit code $exitCode."
        }

        if (-not (Test-Path -LiteralPath $reportPath)) {
            $output | ForEach-Object { Write-Host $_ }
            throw 'Vitest did not create its JSON result report.'
        }

        $report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
        if (-not $report.success -or $report.numFailedTests -ne 0) {
            throw 'The acceptance UI report contains failed tests.'
        }
        if ($report.numTotalTests -ne $ExpectedCount -or $report.numPassedTests -ne $ExpectedCount) {
            throw "Acceptance UI reported $($report.numPassedTests)/$($report.numTotalTests); expected $ExpectedCount/$ExpectedCount."
        }

        return [int] $report.numPassedTests
    }
    finally {
        if (Test-Path -LiteralPath $reportPath) {
            Remove-Item -LiteralPath $reportPath -Force
        }
    }
}

function Invoke-PythonGroup {
    param(
        [Parameter(Mandatory)] [string] $Label,
        [Parameter(Mandatory)] [string] $PythonRuntime,
        [Parameter(Mandatory)] [object[]] $Suites,
        [Parameter(Mandatory)] [int] $ExpectedCount,
        [string] $PythonPath
    )

    Write-Host "Running $Label..." -ForegroundColor Cyan
    $groupTotal = 0
    $previousPythonPath = $env:PYTHONPATH

    if ($PythonPath) {
        $env:PYTHONPATH = $PythonPath
    }

    try {
        foreach ($suite in $Suites) {
            $groupTotal += Invoke-CountedTests `
                -Label "$Label ($($suite.Pattern))" `
                -Executable $PythonRuntime `
                -Arguments @('-m', 'unittest', 'discover', '-s', $suite.StartDirectory, '-p', $suite.Pattern, '-q') `
                -CountPattern 'Ran\s+(\d+)\s+tests?' `
                -ExpectedCount $suite.Count
        }
    }
    finally {
        $env:PYTHONPATH = $previousPythonPath
    }

    if ($groupTotal -ne $ExpectedCount) {
        throw "$Label totalled $groupTotal tests; expected $ExpectedCount."
    }

    Write-Host ("  PASS  {0}/{0}" -f $groupTotal) -ForegroundColor Green
    return $groupTotal
}

$pythonRuntime = Resolve-PythonRuntime
$grandTotal = 0

Write-Host 'Running web, API and UI tests...' -ForegroundColor Cyan
$javascriptTotal = 0
$javascriptTotal += Invoke-VitestAcceptanceTests -RepositoryRoot $repoRoot -ExpectedCount 54
$javascriptTotal += Invoke-CountedTests -Label 'Inactivity' -Executable 'npm.cmd' -Arguments @('run', 'test:inactivity') -CountPattern '# tests\s+(\d+)' -ExpectedCount 19
$javascriptTotal += Invoke-CountedTests -Label 'Stride display' -Executable 'npm.cmd' -Arguments @('run', 'test:stride-display') -CountPattern '# tests\s+(\d+)' -ExpectedCount 12
$javascriptTotal += Invoke-CountedTests -Label 'Motion summary' -Executable 'npm.cmd' -Arguments @('run', 'test:november-motion') -CountPattern '# tests\s+(\d+)' -ExpectedCount 4
Write-Host ("  PASS  {0}/{0}" -f $javascriptTotal) -ForegroundColor Green
$grandTotal += $javascriptTotal

$grandTotal += Invoke-PythonGroup -Label 'sleep analytics tests' -PythonRuntime $pythonRuntime -PythonPath (Join-Path $repoRoot 'Data\Simulation') -ExpectedCount 8 -Suites @(
    @{ StartDirectory = 'sleep_data/tests'; Pattern = 'test_*.py'; Count = 8 }
)

$grandTotal += Invoke-PythonGroup -Label 'turning-stability analytics tests' -PythonRuntime $pythonRuntime -ExpectedCount 29 -Suites @(
    @{ StartDirectory = 'feature_index/Turning stability/turning_stability_baseline_no_traing_model/code'; Pattern = 'test_*.py'; Count = 29 }
)

$grandTotal += Invoke-PythonGroup -Label 'postural-sway analytics tests' -PythonRuntime $pythonRuntime -ExpectedCount 71 -Suites @(
    @{ StartDirectory = 'Training_Model/Postural sway'; Pattern = 'test_analyze_sway.py'; Count = 7 },
    @{ StartDirectory = 'Training_Model/Postural sway'; Pattern = 'test_sway.py'; Count = 26 },
    @{ StartDirectory = 'Training_Model/Postural sway'; Pattern = 'test_sway_baseline.py'; Count = 8 },
    @{ StartDirectory = 'Training_Model/Postural sway'; Pattern = 'test_sway_results.py'; Count = 6 }
)

$grandTotal += Invoke-PythonGroup -Label 'stride-variability analytics tests' -PythonRuntime $pythonRuntime -ExpectedCount 63 -Suites @(
    @{ StartDirectory = 'Training_Model/Stride variability'; Pattern = 'test_stride_variability.py'; Count = 18 },
    @{ StartDirectory = 'Training_Model/Stride variability'; Pattern = 'test_stride_ml.py'; Count = 12 },
    @{ StartDirectory = 'Training_Model/Stride variability'; Pattern = 'test_stride_baseline.py'; Count = 18 }
)

if ($grandTotal -ne 260) {
    throw "The complete suite totalled $grandTotal tests; expected 260."
}

Write-Host ''
Write-Host '========================================' -ForegroundColor Green
Write-Host '       ALL 260/260 TESTS PASSED' -ForegroundColor Green
Write-Host '========================================' -ForegroundColor Green

