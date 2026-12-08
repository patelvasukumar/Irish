# Irish Frontend Development Guide

## Prerequisites

- Node.js and npm
- Git
- Expo-compatible development environment

## Installation

From the project root:

    cd frontend
    npm install

## Run the Web Application

    npm run web

Open the local URL displayed in the terminal.

## TypeScript Validation

    npm run typecheck

## Backend Connection

- Start the backend before testing API-dependent features.
- Open Settings in the Irish application.
- Verify the configured backend URL.
- Use Test Connection to check backend availability.

## Development Guidelines

- Use shared design tokens from theme.ts.
- Reuse common UI components.
- Preserve existing API functionality.
- Test desktop and mobile layouts.
- Run TypeScript validation before committing.
- Never commit credentials or environment secrets.
