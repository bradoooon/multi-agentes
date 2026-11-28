# Sistema multiagente DevSecOps — Tienda en línea

Prototipo del proyecto final: ocho agentes de IA (Orquestador, Analista, Diseñador, Programador, Tester,
Security, DevOps y Monitor) que automatizan el ciclo DevSecOps de una tienda en línea hecha con FastAPI,
con dos puntos de **supervisión humana** y un pipeline CI/CD en **GitHub Actions** con SAST, SCA, DAST,
contenedores y monitoreo.

```
Product Owner ─► Orquestador ─┬─► Analista ──► historias de usuario (+ issues en GitHub Projects)
                              ├─► Diseñador ─► componentes, UML (Mermaid), modelo de amenazas STRIDE
                              ├─► ✋ Aprobación humana del diseño
                              ├─► Programador ─► código en app/tienda
                              ├─► Tester ─────► pruebas pytest + cobertura   ─┐ si falla, regresa
                              ├─► Security ───► SAST + SCA                  ─┘ al Programador
                              ├─► ✋ Aprobación humana de la liberación
                              ├─► DevOps ─────► pipeline, Docker, Trivy, despliegue
                              └─► Monitor ────► salud, errores, latencia, alertas
```

Todos los agentes regresan al **Orquestador**, que decide el siguiente paso con reglas deterministas
(quality gates). Así cada decisión queda registrada y se puede explicar.

---

## Índice

1. [Requisitos](#1-requisitos)
2. [Instalación local](#2-instalación-local)
3. [Primera ejecución (modo demostración, sin IA)](#3-primera-ejecución-modo-demostración-sin-ia)
4. [Conectar un modelo de lenguaje real](#4-conectar-un-modelo-de-lenguaje-real)
5. [Configurar el repositorio en GitHub](#5-configurar-el-repositorio-en-github)
6. [Ejecutar los agentes desde GitHub Actions](#6-ejecutar-los-agentes-desde-github-actions)
7. [El pipeline CI/CD DevSecOps](#7-el-pipeline-cicd-devsecops)
8. [Monitoreo con Prometheus y Grafana](#8-monitoreo-con-prometheus-y-grafana)
9. [Métricas de evaluación](#9-métricas-de-evaluación)
10. [Cómo personalizar o agregar un agente](#10-cómo-personalizar-o-agregar-un-agente)
11. [Estructura del repositorio](#11-estructura-del-repositorio)
12. [Problemas comunes](#12-problemas-comunes)
13. [Guion para la demostración en clase](#13-guion-para-la-demostración-en-clase)

---

## 1. Requisitos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12 o 3.13 | Agentes y aplicación |
| Git | cualquiera reciente | Control de versiones |
| Cuenta de GitHub | gratuita | Repositorio, Actions, Projects, GitHub Models |
| Docker Desktop | opcional | Construir la imagen y levantar Prometheus/Grafana |
| Visual Studio Code | opcional | Editor |

## 2. Instalación local

```bash
git clone https://github.com/<usuario>/devsecops-agentes.git
cd devsecops-agentes

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Linux / macOS:         source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env          # en Windows: copy .env.example .env
```

Comprueba que la aplicación y los agentes están bien:

```bash
cd app && python -m pytest -q && cd ..        # 11 pruebas de la tienda
python -m pytest tests_agentes -q             # 9 pruebas del sistema multiagente
```

## 3. Primera ejecución (modo demostración, sin IA)

Con `LLM_PROVIDER=mock` (valor por defecto) los agentes usan respuestas predefinidas. No necesitas llaves
ni Internet, y el resultado siempre es el mismo, ideal para practicar la presentación.

```bash
python -m agents.main
```

Qué vas a ver:

1. El **Analista** genera 3 historias de usuario (crear cupón, aplicar cupón, proteger la administración).
2. El **Diseñador** genera endpoints, diagramas Mermaid y amenazas STRIDE.
3. ✋ El sistema se **pausa** y te pregunta si apruebas el diseño (escribe `y`).
4. **Iteración 1**: el Programador entrega código con un error de cálculo → el **Tester** lo detecta
   (1 prueba falla) → el Orquestador regresa el trabajo al Programador.
5. **Iteración 2**: las pruebas pasan, pero **Security** encuentra un secreto en el código, MD5 y una
   comparación insegura de tokens → regresa al Programador.
6. **Iteración 3**: todo pasa. ✋ Se pide tu aprobación para liberar.
7. **DevOps** revisa el Dockerfile, genera el pipeline y los manifiestos (Docker Compose y Kubernetes),
   construye la imagen si Docker está encendido.
8. **Monitor** genera tráfico sintético y mide salud, errores y latencia p95.
9. Se imprime la tabla de métricas.

Resultados de cada ejecución en `runs/<fecha-hora>/`:

```
runs/20261122-215539-e5e3/
├── REPORTE.md          ← métricas, tiempo por agente y bitácora de decisiones
├── report.json
└── proyecto/           ← copia de la app modificada por los agentes
    ├── docs/historias_usuario.md, docs/diseno.md
    ├── tienda/features/cupones.py, tests/test_cupones.py
    ├── deploy/docker-compose.deploy.yml, deploy/k8s-deployment.yaml
    ├── .github/workflows/ci-devsecops.yml
    └── reports/  (pytest por iteración, seguridad por iteración, PULL_REQUEST.md)
runs/historial.csv      ← una fila por ejecución (para comparar ejecuciones)
```

Opciones útiles:

```bash
python -m agents.main --auto-approve                            # sin pausas (así corre en CI)
python -m agents.main --requisito "Quiero una lista de deseos"  # otro requerimiento (requiere LLM real)
python -m agents.main --requisito-archivo requisitos.txt
python -m agents.graph                                          # imprime el grafo en Mermaid
```

> En modo `mock` siempre se ejecuta el escenario de cupones, sin importar el requerimiento.

## 4. Conectar un modelo de lenguaje real

Edita `.env` y elige **una** opción:

### Opción A — GitHub Models (recomendada, gratis)

1. GitHub → *Settings* → *Developer settings* → *Personal access tokens* → *Fine-grained tokens* →
   *Generate new token*.
2. En *Permissions* → *Account permissions* → **Models: Read-only**. Si quieres que el Analista cree
   issues, agrega acceso al repositorio con **Issues: Read and write**.
3. En `.env`:
   ```
   LLM_PROVIDER=github
   LLM_MODEL=openai/gpt-4o-mini
   GITHUB_TOKEN=github_pat_...
   GITHUB_REPOSITORY=<usuario>/devsecops-agentes   # opcional, para crear issues
   ```
   En GitHub Actions no necesitas token: el workflow usa `GITHUB_TOKEN` con el permiso `models: read`.

### Opción B — Ollama (local, sin Internet, gratis)

```bash
# instala Ollama desde https://ollama.com y luego:
ollama pull llama3.1
```
```
LLM_PROVIDER=ollama
LLM_MODEL=llama3.1
```
Los modelos pequeños a veces devuelven JSON inválido; si pasa, usa un modelo más grande o la opción A.

### Opción C — Gemini, Groq, OpenAI o Anthropic

```
LLM_PROVIDER=gemini      # GEMINI_API_KEY=...     modelo por defecto: gemini-4-hydrogen
LLM_PROVIDER=groq        # GROQ_API_KEY=...       modelo por defecto: llama-3.3-70b-versatile
LLM_PROVIDER=openai      # OPENAI_API_KEY=...     modelo por defecto: gpt-4o-mini
LLM_PROVIDER=anthropic   # ANTHROPIC_API_KEY=...  indica LLM_MODEL con el modelo que uses
```

Las instrucciones (rol) de cada agente están en `agents/prompts.py`. Con un LLM real el Programador puede
necesitar más o menos iteraciones; el límite lo pone `MAX_ITERATIONS`.

## 5. Configurar el repositorio en GitHub

Haz esto **una sola vez** (lo puede hacer quien sea dueño del repositorio).

### 5.1 Subir el código

```bash
git init -b main
git add .
git commit -m "Prototipo sistema multiagente DevSecOps"
git remote add origin https://github.com/<usuario>/devsecops-agentes.git
git push -u origin main
```

Agrega a tus compañeros: *Settings* → *Collaborators* → *Add people*.

### 5.2 Permisos de Actions

*Settings* → *Actions* → *General* → *Workflow permissions*:

- ☑ **Read and write permissions**
- ☑ **Allow GitHub Actions to create and approve pull requests**

### 5.3 Ambiente con aprobación humana (supervisión antes de producción)

*Settings* → *Environments* → *New environment* → nombre **`produccion`** →
☑ **Required reviewers** → agrega a uno o dos integrantes del equipo.
El job `desplegar-produccion` se detendrá hasta que alguno apruebe.

### 5.4 Proteger la rama `main`

*Settings* → *Branches* (o *Rules* → *Rulesets*) → regla para `main`:

- ☑ Require a pull request before merging (1 aprobación)
- ☑ Require status checks to pass: `Calidad y pruebas`, `SAST`, `SCA`, `Build Docker + Trivy`

### 5.5 Variables y secretos (todos opcionales)

*Settings* → *Secrets and variables* → *Actions*:

| Tipo | Nombre | Valor | Para qué |
|---|---|---|---|
| Variable | `LLM_PROVIDER` | `github` | Proveedor para la revisión automática de PR |
| Variable | `SONAR_ENABLED` | `true` | Activa el job de SonarQube Cloud |
| Secreto | `SONAR_TOKEN` | token de sonarcloud.io | Análisis de calidad |
| Secreto | `DEPLOY_HOOK_URL` | URL del deploy hook (Render, Railway, etc.) | Despliegue real |
| Secreto | `AGENTES_PAT` | token con *Contents* y *Pull requests* | Para que el PR creado por los agentes dispare el pipeline |
| Secreto | `OPENAI_API_KEY` / `GROQ_API_KEY` / `ANTHROPIC_API_KEY` | llave | Solo si no usas GitHub Models |

**SonarQube Cloud (opcional):** entra a sonarcloud.io con GitHub, importa el repositorio, desactiva
*Automatic Analysis*, copia el token a `SONAR_TOKEN` y edita `sonar-project.properties` con tu
organización y llave de proyecto.

### 5.6 GitHub Projects (gestión del proyecto)

1. En tu perfil u organización → *Projects* → *New project* → plantilla **Board**.
2. Columnas: *Backlog*, *Sprint actual*, *En progreso*, *En revisión*, *Hecho*.
3. *Settings* del proyecto → *Workflows* → activa **Auto-add to project** para el repositorio.
   Las historias que crea el Agente Analista (issues con etiqueta `historia-de-usuario`) aparecerán solas.
4. Crea las etiquetas `historia-de-usuario`, `prioridad:alta`, `prioridad:media`, `prioridad:baja`
   (*Issues* → *Labels*).

## 6. Ejecutar los agentes desde GitHub Actions

*Actions* → **Agentes DevSecOps** → *Run workflow* → escribe el requerimiento y elige el proveedor.

El workflow:

1. Ejecuta los ocho agentes con `--auto-approve` (en CI la supervisión humana se traslada al PR).
2. Copia el código y las pruebas generadas a `app/`, y la documentación a `docs/agentes/`.
3. Abre un **Pull Request** con la descripción escrita por el Agente DevOps.
4. Sube `runs/` como artefacto descargable (reportes y métricas).

Después, el equipo revisa el PR, el pipeline corre y, al fusionar a `main`, se pide la aprobación del
ambiente `produccion`.

> Un PR creado con `GITHUB_TOKEN` no dispara otros workflows (regla de GitHub para evitar ciclos).
> Si quieres que el pipeline corra solo en ese PR, crea el secreto `AGENTES_PAT`; si no, cierra y reabre el PR.

## 7. El pipeline CI/CD DevSecOps

Archivo: `.github/workflows/ci-devsecops.yml` (generado desde `agents/templates/ci-devsecops.yml`).

| Job | Herramientas | Falla si… |
|---|---|---|
| Calidad y pruebas | Ruff, Pytest, pytest-cov | hay errores de lint, falla una prueba o la cobertura es menor a 80 % |
| Pruebas del sistema multiagente | Pytest + demostración mock | falla la lógica del orquestador o el flujo completo |
| SAST | Semgrep (OWASP Top 10, secretos), Bandit | hay hallazgos de severidad alta |
| SCA | pip-audit (base OSV) | una dependencia tiene vulnerabilidad conocida |
| SonarQube Cloud | SonarScanner | no se cumple el quality gate (opcional) |
| Revisión IA (solo PR) | Agente Security + GitHub Models | nunca bloquea; deja un comentario |
| Build Docker + Trivy | Docker, Trivy | la imagen tiene vulnerabilidades CRITICAL con corrección disponible |
| Staging + DAST | Docker, curl, OWASP ZAP (API scan con OpenAPI) | la app no arranca o fallan las pruebas de humo |
| Despliegue a producción | GHCR, deploy hook | requiere aprobación humana del ambiente `produccion` |

Los resultados de Semgrep aparecen en *Security* → *Code scanning*. Los reportes de pruebas y de ZAP
se descargan desde la ejecución del workflow (*Artifacts*).

## 8. Monitoreo con Prometheus y Grafana

```bash
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Tienda (Swagger) | http://localhost:8000/docs |
| Métricas | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 (pestaña *Alerts*) |
| Grafana | http://localhost:3000 — usuario `admin`, contraseña `admin` → dashboard *Tienda en línea — operación* |

Para que el **Agente Monitor** lea Prometheus en lugar del monitoreo sintético, en `.env`:

```
PROMETHEUS_URL=http://localhost:9090
```

Alertas definidas en `monitoring/alertas.yml`: `AplicacionCaida`, `TasaDeErroresAlta` (> 1 % de 5xx) y
`LatenciaAlta` (p95 > 300 ms).

## 9. Métricas de evaluación

| Métrica | Indicador | Dónde se obtiene |
|---|---|---|
| Productividad | Tiempo de entrega | `duracion_total_s` en `REPORTE.md` |
| DevOps | Lead time de cambios | `scripts/metricas_dora.py` |
| Operación | MTTR | `scripts/metricas_dora.py` |
| Automatización | % de tareas completadas automáticamente | `automatizacion_pct` |
| Calidad | Errores detectados antes de la integración | `defectos_detectados_antes_integracion` |
| Seguridad | Vulnerabilidades identificadas y corregidas | `vulnerabilidades_identificadas` / `_corregidas` |
| Eficiencia | Tiempo promedio por tarea | `tiempo_promedio_por_tarea_s` |
| Pruebas | % de cobertura | `cobertura_pct` |
| Confiabilidad | % de ejecuciones exitosas del pipeline | `scripts/metricas_dora.py` |

```bash
export GITHUB_TOKEN=github_pat_...         # en PowerShell: $env:GITHUB_TOKEN="..."
python scripts/metricas_dora.py <usuario>/devsecops-agentes --dias 30
```

Para el informe: ejecuta los agentes varias veces (por ejemplo 5 en mock y 5 con LLM real) y usa
`runs/historial.csv` para sacar promedios.

## 10. Cómo personalizar o agregar un agente

- **Cambiar el rol de un agente:** edita su texto en `agents/prompts.py`.
- **Cambiar los quality gates:** `MIN_COVERAGE`, `MAX_ITERATIONS` en `.env`; severidades bloqueantes en
  `agents/config.py`.
- **Agregar una regla de seguridad:** agrega una tupla a `RULES` en `agents/tools/security_rules.py`.
- **Agregar un agente** (por ejemplo, un Agente Documentador):
  1. Crea `agents/nodes/documentador.py` con una función `documentador_node(state) -> dict` que regrese
     solo las claves del estado que modifica, más una entrada en `history`.
  2. Regístralo en `WORKERS` dentro de `agents/graph.py`.
  3. Agrega la regla en `decide()` de `agents/orchestrator.py` (cuándo le toca trabajar).
  4. Agrega su prueba en `tests_agentes/`.

## 11. Estructura del repositorio

```
devsecops-agentes/
├── agents/                       Sistema multiagente (LangGraph)
│   ├── main.py                   CLI y supervisión humana
│   ├── graph.py                  Grafo: orquestador + agentes
│   ├── orchestrator.py           Política del Orquestador y compuertas humanas
│   ├── state.py                  Estado compartido
│   ├── config.py · llm.py        Configuración y cliente del modelo
│   ├── prompts.py                Rol de cada agente
│   ├── mock_data.py              Escenario de demostración
│   ├── report.py                 Métricas por ejecución
│   ├── review_pr.py              Revisión automática de PR
│   ├── nodes/                    analyst, designer, developer, tester, security, devops, monitor
│   ├── tools/                    archivos, runners (pytest, bandit, semgrep, pip-audit, docker, trivy),
│   │                             reglas SAST propias, GitHub
│   └── templates/                Plantillas del pipeline y del despliegue
├── app/                          Tienda en línea (FastAPI) + pruebas + Dockerfile
├── tests_agentes/                Pruebas del sistema multiagente
├── .github/workflows/            ci-devsecops.yml y agentes.yml
├── monitoring/                   Prometheus, alertas y dashboard de Grafana
├── scripts/metricas_dora.py      Métricas DORA desde GitHub Actions
├── docker-compose.yml            App + Prometheus + Grafana
└── .env.example
```

## 12. Problemas comunes

| Síntoma | Solución |
|---|---|
| `ModuleNotFoundError: agents` | Ejecuta los comandos desde la raíz del repositorio y con el entorno virtual activo |
| `docker build: omitida` | Docker Desktop no está encendido; el flujo continúa sin imagen |
| `semgrep: omitida` | Normal en Windows; Semgrep sí corre en GitHub Actions |
| `pip-audit: error` | Necesita Internet para consultar la base OSV |
| `Falta la variable GITHUB_TOKEN` | Revisa `.env` o vuelve a `LLM_PROVIDER=mock` |
| `El modelo no devolvió JSON válido` | Usa un modelo más grande o baja `LLM_TEMPERATURE` a 0 |
| El flujo termina en `bloqueado` | El Programador no logró pasar las pruebas o seguridad en `MAX_ITERATIONS`; revisa `reports/` |
| El workflow no puede crear el PR | Activa el permiso de la sección 5.2 |
| SARIF no se sube en un repositorio privado | Code scanning requiere repositorio público o GitHub Advanced Security |

## 13. Guion para la demostración en clase

Unos 7 minutos:

1. **Arquitectura (1 min):** `python -m agents.graph` y pega el resultado en https://mermaid.live.
2. **Ejecución local (3 min):** `python -m agents.main`. Señala cuando el Tester atrapa el error, cuando
   Security bloquea el secreto y cuando el sistema pide aprobación humana.
3. **Evidencia (1 min):** abre `runs/<id>/REPORTE.md` y `proyecto/reports/security_iter2.json`.
4. **GitHub (2 min):** muestra una ejecución de *Agentes DevSecOps*, el PR que abrió, el pipeline en verde,
   la pestaña *Security* y la aprobación pendiente del ambiente `produccion`.
5. **Monitoreo (opcional):** dashboard de Grafana con `docker compose up -d`.

Lleva una ejecución exitosa grabada o en capturas por si falla Internet en el salón.
