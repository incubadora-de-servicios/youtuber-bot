# Self-Optimizing Content System — Niche-Based

Este proyecto define un **sistema general de generación y publicación de contenido**, orientado a **un nicho X**, capaz de producir distintos **formatos de video** (p. ej. música ambiental o videos explicativos) y **auto-optimizarse** en función del rendimiento observado en múltiples plataformas.

El sistema no está acoplado a un tipo de contenido concreto: la música ambiental es **un caso particular** dentro de una arquitectura más amplia.

---

## 🎯 Objetivo

Construir un sistema que:

* Opera dentro de **un nicho bien definido**
* Genera ideas nuevas basadas en datos históricos
* Produce videos con variación orgánica de parámetros
* Publica en varias plataformas (YouTube, X, etc.)
* Aprende qué combinaciones funcionan mejor

El foco está en **optimización iterativa**, no en producción masiva.

---

## 🧠 Arquitectura general

```
optimization_engine
        │
        ▼
concept_engine ──▶ content_engine ──▶ compositor ──▶ publisher
        │                │                 │              │
        └─────────────── analytics ◀────────┴──────────────┘
                         │
                   parameter_store
```

Sistema con **feedback cerrado**, extensible a múltiples formatos y plataformas.

---

## 🔁 Iteración básica del sistema

Cada iteración ejecuta el siguiente ciclo:

1. El **Optimization Engine** decide qué explorar o explotar
2. El **Concept Engine** genera una nueva idea concreta
3. El **Content Engine** produce el video (audio + visual)
4. El **Publisher** lo sube a plataformas
5. El **Analytics Engine** recoge métricas
6. Se actualizan los parámetros del sistema

Este ciclo se repite de forma continua.

---

## 1️⃣ Concept Engine (Generación de ideas)

Responsable de transformar el estado del sistema en una **idea accionable**.

### Espacio de parámetros (ejemplos)

* Tema / subtema
* Duración del video
* Formato (ambient / explicativo / mixto)
* Tono: serio ⇄ neutro ⇄ satírico
* Nivel de densidad informativa
* Ritmo narrativo
* Hora y plataforma de publicación

### Output (schema)

```json
{
  "concept_id": "uuid",
  "niche": "X",
  "channel": "channel-x",
  "language": "en",
  "format": "explanatory",
  "topic": "Why rain sounds help sleep",
  "duration_sec": 480,
  "tone": "neutral",
  "humor_level": 0.1,
  "music_profile_id": null,
  "visual_profile_id": "vp_04",
  "publish_targets": ["youtube", "x"],
  "seed": 7
}
```

El Concept Engine está **sesgado por datos históricos**, no es puramente aleatorio.

---

## 2️⃣ Content Engine (Generación de contenido)

Capa responsable de producir el material audiovisual según el formato elegido.

### Formatos soportados

* Música ambiental
* Videos explicativos
* (Extensible a otros: shorts, clips, narrados, etc.)

El formato define **qué submotor se activa**.

---

## 2.1 Submotor: Música ambiental

### Propósito

Generar audio y visuales diseñados para **consumo pasivo prolongado**.

### Parámetros típicos

* Duración larga (1 h o más)
* Baja variación
* Tono emocional estable
* Movimiento visual mínimo

### Componentes

* Motor musical procedural (o híbrido)
* Visuales loop + animación lenta
* Normalización y render largo

Este submotor prioriza **retención y tiempo total de sesión**.

---

## 2.2 Submotor: Videos explicativos

### Propósito

Transmitir información o ideas dentro del nicho.

### Parámetros típicos

* Duración corta–media (2–15 min)
* Narrativa estructurada
* Variación tonal controlada
* Densidad informativa ajustable

### Componentes

* Guion generado o asistido
* Voz sintética (TTS)
* Visuales:

  * Slides
  * B‑roll
  * Animaciones simples

Este submotor prioriza:

* Retención temprana
* Finalización del video

---

## 3️⃣ Compositor

Responsable de ensamblar todos los activos generados en un video final.

### Características

* Configuración declarativa
* Reproducibilidad
* Ajustes por plataforma (aspect ratio, duración)

---

## 4️⃣ Publisher (Multi‑plataforma)

Encargado de subir y programar el contenido.

### Plataformas objetivo

* YouTube (long-form / shorts)
* X (video nativo)
* Extensible a otras

Cada plataforma tiene:

* Límites propios
* Métricas específicas

---

## 5️⃣ Analytics Engine

Recolecta y normaliza métricas desde cada plataforma.

### Métricas comunes

* Impresiones
* CTR
* Retención
* Tiempo de visualización

### Métricas dependientes del formato

* Ambient: tiempo total de sesión
* Explicativo: % de finalización

---

## 6️⃣ Optimization Engine

Núcleo adaptativo del sistema.

### Variables optimizadas

* Tema
* Duración
* Formato
* Tono / humor / seriedad
* Estilo visual
* Perfil musical (si aplica)

### Estrategia

* Optimización local dentro del nicho
* Exploración limitada y orgánica
* Decaimiento de datos antiguos

El sistema **no busca viralidad extrema**, sino estabilidad creciente.

---

## 7️⃣ Parameter Store

Fuente de verdad del sistema.

Contiene:

* Historial de iteraciones
* Parámetros y pesos
* Resultados por plataforma

Define el **comportamiento emergente** del sistema.

---

## 📈 Qué se aprende con el tiempo

* Qué duraciones funcionan mejor
* Qué tono maximiza retención
* Qué formatos conviven mejor
* Qué plataformas responden mejor a cada tipo de contenido

---

## 🚀 Roadmap

### Fase 1

* Dos nichos en paralelo, cada uno con su configuración y su canal
* Un formato por nicho

### Fase 2

* Múltiples formatos
* Optimización básica

### Fase 3

* Multi‑plataforma
* Sistema estable y autónomo

---

## 📜 Principio rector

> Cada video es un experimento controlado.
> El sistema existe para **mejorar el siguiente experimento**, no para maximizar el actual.

Este enfoque convierte la creación de contenido en un **proceso adaptativo continuo**.

---

## 🛠️ Instalación y uso (Fase 0)

Requiere Python 3.10 o posterior.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
```

### Rutas de almacenamiento

Las dos rutas son obligatorias y absolutas. No hay valores por defecto. Se pueden
dar con variables de entorno o con las opciones `--db` y `--runs`, que tienen prioridad.

```bash
export YOUTUBER_BOT_DB=/datos/youtuber_bot.db
export YOUTUBER_BOT_RUNS=/datos/runs
```

**Importante:** una instancia de Celaut puede perder su disco local. Las dos rutas deben
estar en un almacenamiento duradero que sobreviva a la instancia. Si un comando indica
que la base de datos no existe después de un reinicio, compruebe el almacenamiento
antes de ejecutar `init`, porque `init` crea una base de datos vacía.

### Nichos

| Configuración | Contenido | Idioma |
|---|---|---|
| `config/ambient_medieval_fantasy.yaml` | Música épica de fantasía medieval, videos de una hora | `en` |
| `config/explanatory_home_electricity.yaml` | Uso y ahorro de electricidad en el hogar en España | `es` |

Cada nicho publica en su propio canal. Los nombres de canal actuales son provisionales
(`placeholder-...`). El canal y el idioma forman parte del concepto, así que un cambio
crea un `concept_id` nuevo.

### Flujo de trabajo

```bash
youtuber-bot init
youtuber-bot create --config config/ambient_medieval_fantasy.yaml --seed 7   # muestra el concept_id
youtuber-bot add-render <concept_id> <directorio> --engines engines.json     # muestra el manifest_hash
youtuber-bot show <concept_id>          # concepto, renders y aprobaciones
youtuber-bot verify <manifest_hash>
youtuber-bot publish <manifest_hash>    # solo simulación (dry-run)
youtuber-bot approve <manifest_hash> --approver "Nombre"
```

La misma configuración y la misma semilla producen el mismo `concept_id`. Un concepto
puede tener muchos renders. `add-render` copia los archivos a
`runs/<concept_id>/<manifest_hash>/`; un render nuevo nunca reemplaza a otro. En la
base de datos no se pueden modificar ni borrar conceptos, renders, aprobaciones,
publicaciones ni métricas.

`--engines` es opcional. Es una lista JSON con los motores que generaron el render:

```json
[
  {
    "role": "speech",
    "name": "nombre-del-motor",
    "version": "1.0",
    "model_hash": null,
    "parameters": [{"name": "speed", "value": 1.0}],
    "seed": 7
  }
]
```

`role` puede ser `speech`, `music` o `illustration`. `model_hash` es el SHA-256 del modelo,
o `null` si el motor no usa un modelo. Un modelo en GPU puede dar un resultado distinto
en otro hardware, aunque la semilla sea la misma. Por eso, los hashes de los archivos
guardados son el registro de lo que se generó.

### Aprobación manual

`approve` verifica los archivos, muestra el contenido del render y pide confirmación a una
persona en una terminal interactiva. No acepta respuestas por tubería ni tiene una opción
para omitir la pregunta. La aprobación guarda el nombre, la fecha y el `manifest_hash`
exacto. Si el render cambia, su hash cambia y necesita una aprobación nueva. El nombre es
el que escribe la persona: el sistema no comprueba su identidad.

La publicación real deberá llamar a `require_approval` (`youtuber_bot/approval.py`), que
falla si no hay una aprobación para ese hash o si los archivos cambiaron. La simulación no
necesita aprobación, pero muestra su estado.

Esta versión no genera audio ni video, y no publica en ninguna plataforma.
