# Equidad 4.0 - Dashboard de equidad terapeutica

Prototipo docente de dashboard para explorar equidad en acceso a diagnostico, seguimiento y terapias innovadoras con datos sinteticos.

No debe usarse para diagnostico medico, toma de decisiones clinicas reales ni validacion epidemiologica.

## Arranque rapido

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Para ejecutar comprobaciones:

```powershell
pytest
```

## Datos

La app carga automaticamente ficheros `.xlsx`, `.xls` y `.csv` ubicados en `data/`. Si no encuentra datos externos, usa `data/pacientes_sinteticos_sample.csv`.

Columnas recomendadas:

- `paciente_id`, `edad`, `sexo`, `comunidad`, `provincia`, `localidad`, `centro`
- `sintomas`, separados por comas, punto y coma o barras
- `gravedad`, `progresion`, `hospitalizaciones_12m`, `demora_dias`
- `biomarcadores`, `adherencia`, `coste_estimado`, `visitas_previstas`
- `vulnerabilidad_social`, `ruralidad`, `distancia_km`, `sin_seguimiento`

## Vistas incluidas

- Cohorte: filtros, metricas y tabla priorizada.
- Equidad territorial: comparativas por comunidad, provincia, localidad o centro.
- Pacientes similares: parejas de pacientes de distintas localidades con sintomas compartidos.
- Paciente: explicabilidad del IET-P y contribucion de cada subindice.

## Marco IET-P inicial

El indice combina cuatro subindices de 0 a 100:

- IC: necesidad clinica, peso 0.40.
- IBE: beneficio esperado, peso 0.30.
- IE: sostenibilidad/informacion economica, peso 0.10.
- IS: desventaja social y territorial, peso 0.20.

Puede sumar un corrector de equidad de 0 a 10 puntos por alta vulnerabilidad social o territorial. La salida es una recomendacion de ruta, no una decision clinica automatica. El coste nunca funciona como criterio excluyente por si solo.
