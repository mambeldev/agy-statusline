# agy-statusline

Barra de estado personalizada (*custom statusline*) para **Antigravity CLI (`agy`)** que muestra en tiempo real el consumo de cuota de tokens (**Día / 5h** y **Semana**), el tiempo restante de renovación, el estado del agente, el directorio actual, la rama de Git y el modelo activo.

---

## Vista previa

```text
 ● active agy-statusline (main)                [Day: 14.5% (2h15m) / Week: 42.0% (Fri)]  [Gemini 2.5 Pro] 
```

Cuando la cuota semanal se renueva el día de hoy (según tu zona horaria local), cambia automáticamente a cuenta regresiva:

```text
 ● active agy-statusline (main)         [Day: 14.5% (2h15m) / Week: 42.0% (Today 18h5m)]  [Gemini 2.5 Pro] 
```

### Diseño adaptativo (Responsive)

El script mide automáticamente el ancho de tu terminal y adapta la vista en niveles para evitar cortes de línea:

| Ancho de terminal | Formato mostrado |
| :--- | :--- |
| **>= 95 columnas** | `● active carpeta (rama)          [Day: 14.5% (2h15m) / Week: 42.0% (Fri)]  [Modelo]` |
| **80 - 94 columnas** | `● active carpeta (rama)          [D: 14.5% (2h15m) / W: 42.0% (Fri)]  [Modelo]` |
| **Compacto** | `● active                         [D: 14.5% (2h15m) / W: 42.0% (Fri)]  [Modelo]` |
| **Reducido** | `● active                         [D: 14.5% / W: 42.0%]  [Modelo]` |
| **Mínimo** | `● active                         [14.5%/42.0%] [Modelo]` |

### Código de colores por consumo

* 🟢 **Verde** (`< 50%`): Consumo bajo / normal.
* 🟡 **Amarillo** (`50% - 79.9%`): Consumo moderado.
* 🔴 **Rojo** (`80% - 94.9%`): Consumo alto.
* 🚨 **Rojo en negrita** (`>= 95%`): Cuota próxima a agotarse.

---

## Requisitos

* **Antigravity CLI (`agy`)** instalado.
* **Python 3.7+** (funciona de fábrica con el Python 3.9 incluido en **macOS** y cualquier distribución **Linux**, sin instalar paquetes ni dependencias externas).

---

## Instalación rápida (1 línea, sin clonar repositorio)

Ejecuta en tu terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/mambeldev/agy-statusline/main/statusline.py -o /tmp/statusline.py && python3 /tmp/statusline.py --install
```

*(O si ya clonaste el repositorio, ejecuta `python3 statusline.py --install`).*

Este comando:
1. Instala el script en `~/.gemini/antigravity-cli/statusline.py` con permisos de ejecución.
2. Crea el comando global **`agy-statusline`** en `~/.local/bin/agy-statusline` (el mismo directorio que usa `agy`).
3. Configura `~/.gemini/antigravity-cli/settings.json` conservando intactos todos tus demás ajustes.

---

## Cómo actualizar

Desde cualquier carpeta en tu terminal, ejecuta:

```bash
agy-statusline update
```

Descargará automáticamente la última versión desde GitHub usando la librería estándar de Python y te indicará si hubo cambios (`v1.x.x -> v1.y.y`).

---

## Comandos del CLI `agy-statusline`

El comando valida estrictamente las palabras clave recibidas (si escribes un argumento inválido, mostrará un mensaje de error sin modificar tu configuración):

* `agy-statusline update` — Descarga e instala la última versión desde GitHub.
* `agy-statusline on` — Activa la barra (y repara automáticamente `settings.json` si la ruta se desconfiguró).
* `agy-statusline off` — Desactiva temporalmente la barra personalizada.
* `agy-statusline test` — Muestra una vista previa en tu terminal actual.
* `agy-statusline version` — Muestra la versión instalada.
* `agy-statusline uninstall` — Elimina la configuración personalizada, el comando global y restaura la barra original de `agy`.

*(Nota: si clonaste el repositorio para desarrollo local y prefieres usar el archivo directo sin copiarlo, ejecuta `python3 statusline.py --install-here`).*

---

## Instalación o actualización con IA

Si estás usando **Antigravity (`agy`)**, Claude Code o Cursor, pídele al agente:

> *"Instala (o actualiza) este statusline para agy."*

El archivo [`AGENTS.md`](./AGENTS.md) guía al agente para ejecutar el instalador/actualizador integrado en un solo paso.

---

## Comandos útiles dentro del chat de `agy`

También puedes alternar la barra desde dentro de una sesión abierta de `agy`:

* `/statusline` — **(Recomendado)** Alterna entre activar y desactivar la barra personalizada sin riesgo de errores de tipeo.
* `/statusline on` — Activa la barra personalizada.
* `/statusline off` — Desactiva temporalmente la barra personalizada y vuelve a la predeterminada.
* `/statusline reset` — Elimina la configuración personalizada y restaura la barra original de `agy`.

> **⚠️ Nota importante sobre `/statusline` en `agy`:** El comando interno `/statusline <argumento>` pertenece al cliente `agy`. Si dentro de `agy` escribes una palabra que no sea `on`, `off`, `enable`, `disable`, `reset` o `delete` (por ejemplo, `/statusline iff` por error de tipeo), `agy` creerá que `"iff"` es la ruta de un nuevo script y sobrescribirá `settings.json`. Si eso te ocurre, recupéralo ejecutando **`agy-statusline on`** en tu terminal (o `/statusline ~/.gemini/antigravity-cli/statusline.py` dentro de `agy`).

---

## ¿Cómo funciona el cálculo de consumo y renovación?

* **Detección automática de proveedor**:
  * Si usas un modelo nativo (**Gemini**), lee las cuotas `gemini-5h` (ventana diaria/5 horas) y `gemini-weekly` (ventana semanal de 7 días).
  * Si usas un modelo de terceros (**Claude / Sonnet / Opus / Haiku / GPT**), cambia automáticamente a las cuotas `3p-5h` y `3p-weekly`.
* **Tiempos de renovación (`reset_time`)**:
  * **Día / 5h**: Muestra el tiempo restante para que se renueve el ciclo actual, por ejemplo `(2h15m)` o `(45m)`.
  * **Semana**: Convierte la fecha de renovación a tu zona horaria local y muestra el día abreviado en inglés, por ejemplo `(Fri)`. Cuando el día de renovación coincide con hoy, cambia automáticamente a `(Today 18h5m)`.
