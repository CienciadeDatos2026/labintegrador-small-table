# Entrega 5 · Agente Copiloto de Retención

## Contenido

- `01_evaluacion_agente.py`: notebook Databricks que instancia `AgenteRetencion` conectado a `<catalogo>.gold`, ejecuta una demo conversacional multi-turno (agenda de 90 días $\rightarrow$ preparación de llamada con texto sugerido $\rightarrow$ repregunta en memoria $\rightarrow$ guardrail) y evalúa el benchmark completo de **10 casos** (`docs/e5/casos_agente.json`).

## Ejecución local del Chatbot Web (con mascota)

Desde la raíz del repositorio (con `GEMINI_API_KEY` configurada en `.env`):

```powershell
python -m src.agents.web.app
```

Se abrirá `http://127.0.0.1:8000` con la interfaz del **Asistente de Retención**, selector de modelos Gemini verificados, texto sugerido copiable para llamadas y memoria conversacional.

## Evaluación local por consola (10 casos)

```powershell
python -m src.agents.evaluacion
```
