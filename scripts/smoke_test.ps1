param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "."
& $Python -m app --command "what are you doing"
& $Python -m pytest app/tests -q
