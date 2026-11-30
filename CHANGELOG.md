# Changelog

Todas las novedades y cambios relevantes de `agy-statusline` se documentan en este archivo.

## [1.2.1] - 2026-11-30

### Changed
- Cambiado el separador visual entre consumo diario y semanal de `|` a `/` (`[Day: XX% / Week: XX%]`).

## [1.2.0] - 2026-11-30

### Added
- Comando global `agy-statusline` creado automáticamente en `~/.local/bin/agy-statusline` al instalar.
- Auto-actualizador integrado (`agy-statusline update` / `--update`) que descarga e instala la última versión desde GitHub con verificación SSL e integridad SHA-256 sin dependencias externas.
- Control de versión (`__version__`) y subcomando `agy-statusline version` (`--version` / `-v`).
- Comando de instalación rápida en 1 sola línea (`curl ... && python3 ... --install`) en `README.md`.

## [1.1.0] - 2026-11-30

### Changed
- Eliminado el cálculo estimado mensual (`Month`) y el caché en disco (`token_tracker.json`), dejando únicamente las cuotas reales de `agy` (**Day / 5h** y **Week**) de forma 100% *stateless*.
- Compatibilidad nativa con Python 3.7+ (incluyendo Python 3.9 preinstalado en macOS).

### Fixed
- Validación estricta de palabras clave reservadas para evitar fallos o desconfiguración ante errores de tipeo, junto con auto-reparación mediante `on` / `off`.
- Lectura correcta del `100.0%` de consumo cuando `agy` omite `remaining_fraction` (`0.0`) en el payload JSON.
- Auto-instalador integrado (`--install`, `--install-here`, `--uninstall`, `--test`).

## [1.0.0] - 2026-11-25

### Added
- Versión inicial de `agy-statusline` con diseño adaptativo al ancho de la terminal, detección de modelos nativos (Gemini) vs. terceros (Claude/GPT) y código de colores por umbral de uso.
