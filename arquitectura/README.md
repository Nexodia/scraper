# Arquitectura (C4)

`workspace.dsl` describes the **implemented** architecture of the Comparador de precios in Structurizr DSL:
C1 context, C2 containers, C3 of the core, five dynamic views and the local deployment.
`diagramas/` holds the rendered PNG of every view.

## View it

Paste `workspace.dsl` into the Structurizr Playground (https://playground.structurizr.com/), or render it
locally with the Structurizr CLI and PlantUML (Java 17+):

```powershell
structurizr.bat validate -workspace arquitectura\workspace.dsl
structurizr.bat export -workspace arquitectura\workspace.dsl -format plantuml -output out
java -DPLANTUML_LIMIT_SIZE=16384 -jar plantuml.jar -tpng -Sdpi=110 out\*.puml
```

## Conventions

- Every element maps to a file or process in the repository; nothing is a target design.
- The core (`presupuestos` package) is drawn as a container for readability, but it is a library that runs
  inside the Streamlit or CLI process, not a separate service.
- Reply arrows exist only for the dynamic views and carry the tag `Respuesta`; static views hide them.
- View keys: `C1_Contexto`, `C2_Contenedores`, `C3_Nucleo`, `D_VS02_Comparar`, `D_VS03_Presupuesto`,
  `D_Pausa_429`, `D_Sonepar_Sesion`, `D_Agente_JSON`, `DEP_Local`.
