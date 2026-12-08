$ErrorActionPreference = "Stop"

Push-Location $PSScriptRoot

try {
    Write-Host "Running TypeScript validation..."
    npm run typecheck

    if ($LASTEXITCODE -ne 0) {
        throw "TypeScript validation failed."
    }

    Write-Host "Running lint validation..."
    npm run lint

    if ($LASTEXITCODE -ne 0) {
        throw "Lint validation failed."
    }

    Write-Host "Running production web build..."
    npm run build:web

    if ($LASTEXITCODE -ne 0) {
        throw "Production web build failed."
    }

    Write-Host "Frontend validation passed." -ForegroundColor Green
}
finally {
    Pop-Location
}

