param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "."
& $Python -m app @Args
