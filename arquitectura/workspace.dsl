workspace "Comparador de precios" "MVP construido sobre la decision ADR-001 del spike Price Extractor" {

    !identifiers hierarchical

    // Modelo de la arquitectura IMPLEMENTADA (rama product-phase). No describe un diseno objetivo:
    // cada elemento corresponde a un archivo o proceso que existe en el repositorio.

    model {
        presupuestador = person "Usuario comprador" "Necesita saber en que proveedor esta mas barato un producto. Caso validado: un instalador electrico que arma presupuestos."
        agente = person "Agente de IA" "Asistente LLM que consulta precios por la linea de comandos siguiendo AGENTS.md, en vez de navegar los sitios."

        dartel = softwareSystem "Dartel" "Tienda VTEX. APIs publicas de catalogo y busqueda." {
            tags "Proveedor"
        }
        rhona = softwareSystem "Rhona" "CMS propio sin datos estructurados. Paginas HTML de busqueda y producto." {
            tags "Proveedor"
        }
        magento = softwareSystem "Vitel y Estec" "Tiendas Magento 2. API GraphQL publica." {
            tags "Proveedor"
        }
        tecnored = softwareSystem "Tecnored" "Tienda Shopify. Busqueda predictiva y JSON de producto. Limita consultas rapido (429)." {
            tags "Proveedor"
        }
        sonepar = softwareSystem "Sonepar" "Tienda Checkbuy. API con sesion OAuth2; el ingreso exige reCAPTCHA resuelto por una persona." {
            tags "Proveedor" "Restringido"
        }
        otras = softwareSystem "Otras tiendas" "Cualquier tienda cuya pagina de producto publique el precio como dato estructurado (JSON-LD). Ej.: Pernoval." {
            tags "Proveedor"
        }

        sistema = softwareSystem "Comparador de precios" "Encuentra el mismo producto en varios proveedores electricos y los ordena por precio; guarda lo comparado, lo actualiza y lo usa para armar presupuestos en Excel. Uso local." {
            tags "SistemaEvaluado"

            ui = container "Interfaz Streamlit" "Pantalla en espanol con pestanas Comparar, Productos, Buscar, Agregar, Presupuesto y Fuentes. Solo accesible desde el mismo equipo." "Python, Streamlit (presupuestos/app.py)" {
                tags "Frontend"
            }

            cli = container "Linea de comandos" "Mismas operaciones para uso avanzado y para agentes de IA; salida de texto o JSON (--json)." "Python (presupuestos/cli.py)" {
                tags "Frontend"
            }

            nucleo = container "Nucleo de comparacion" "Paquete Python compartido. Se ejecuta dentro del proceso de la interfaz o de la CLI; no es un servicio aparte." "Python (paquete presupuestos)" {
                tags "Nucleo"

                // C3 - Componentes del nucleo (zoom selectivo: aqui se concentran las decisiones del spike).
                operaciones = component "Operaciones compartidas" "Agregar por codigo o link, actualizar precios, verificar sitios." "core.py" {
                    tags "AplicacionC3"
                }
                registro = component "Registro de fuentes" "Elige el adaptador segun la plataforma de cada tienda (sites.json) y normaliza IVA." "paquete sources (registro)" {
                    tags "AplicacionC3"
                }
                adaptadores = component "Adaptadores por plataforma" "Uno por plataforma: VTEX, Magento, Shopify, Rhona y generico JSON-LD. Traducen cada sitio a un mismo formato de listado." "sources/vtex.py, magento.py, shopify.py, rhona.py, generic.py" {
                    tags "IntegracionC3"
                }
                adaptadorSonepar = component "Adaptador Sonepar" "Busqueda, precios en lote y numero de parte con la sesion del usuario; renueva el token en cada uso." "sources/sonepar.py" {
                    tags "IntegracionC3" "Restringido"
                }
                http = component "Cliente HTTP cortes" "Una consulta a la vez por sitio, pausa entre consultas, robots.txt obligatorio, pausa larga ante 403/429." "http.py" {
                    tags "ControlC3"
                }
                comparador = component "Comparador por referencia" "Pieza central: encuentra la misma referencia del fabricante en cada proveedor, clasifica la coincidencia y ordena por precio." "match.py" {
                    tags "AplicacionC3" "Destacado"
                }
                motor = component "Motor de presupuestos" "Calculo como en las planillas reales (neto, descuento por proveedor, tolerancia, IVA) y exportacion a Excel." "quote.py" {
                    tags "AplicacionC3"
                }
                repositorio = component "Repositorio" "Lee y escribe listados, historial de precios y presupuestos." "db.py" {
                    tags "PersistenciaC3"
                }
            }

            db = container "Base de datos local" "Listados guardados, historial de precios y presupuestos (JSON por presupuesto)." "SQLite (data/presupuestos.db)" {
                tags "BaseDatos"
            }
            fuentes = container "Configuracion de fuentes" "Una entrada por tienda: plataforma, direccion y si su precio incluye IVA." "JSON (presupuestos/sites.json)" {
                tags "Archivo"
            }
            sesion = container "Sesion de Sonepar" "Token de renovacion rotativo, cliente y usuario. Fuera del control de versiones." "JSON (data/sonepar_session.json)" {
                tags "Archivo" "Restringido"
            }
            ingreso = container "Asistente de ingreso Sonepar" "Abre una ventana real de navegador en el login de Sonepar y espera a que la persona ingrese; guarda la sesion." "Python, Playwright + Chromium" {
                tags "Auxiliar"
            }
        }

        // ---------------------------------------------------------------- C1
        presupuestador -> sistema "Compara un producto entre proveedores, sigue sus precios y arma presupuestos"
        agente -> sistema "Consulta precios en JSON"
        sistema -> dartel "Consulta catalogo y precios" "HTTPS/JSON"
        sistema -> rhona "Consulta busqueda y fichas" "HTTPS/HTML"
        sistema -> magento "Consulta productos" "HTTPS/GraphQL"
        sistema -> tecnored "Consulta busqueda y productos" "HTTPS/JSON"
        sistema -> sonepar "Busca y obtiene precios con la sesion del usuario" "HTTPS/JSON + OAuth2"
        sistema -> otras "Lee el precio de una ficha de producto" "HTTPS/JSON-LD"
        presupuestador -> sonepar "Ingresa como invitado y resuelve el reCAPTCHA" "Navegador"

        // ---------------------------------------------------------------- C2
        presupuestador -> sistema.ui "Usa la herramienta" "Navegador, localhost"
        agente -> sistema.cli "Ejecuta comandos con --json" "Terminal"
        sistema.ui -> sistema.nucleo "Llama operaciones" "Llamada en proceso"
        sistema.cli -> sistema.nucleo "Llama operaciones" "Llamada en proceso"
        sistema.ui -> sistema.ingreso "Inicia el ingreso al pulsar Conectar Sonepar" "Subproceso"
        sistema.ingreso -> sonepar "Abre la pagina de login" "Navegador real"
        sistema.ingreso -> sistema.sesion "Guarda la sesion obtenida" "Archivo"
        sistema.nucleo -> sistema.db "Lee y escribe" "sqlite3"
        sistema.nucleo -> sistema.fuentes "Lee y actualiza tiendas" "Archivo"
        sistema.nucleo -> sistema.sesion "Lee y renueva el token" "Archivo"
        sistema.nucleo -> dartel "Busca y consulta por codigo" "HTTPS/JSON"
        sistema.nucleo -> rhona "Busca y lee fichas" "HTTPS/HTML"
        sistema.nucleo -> magento "Consulta productos" "HTTPS/GraphQL"
        sistema.nucleo -> tecnored "Busca y consulta variantes" "HTTPS/JSON"
        sistema.nucleo -> sonepar "Busca y obtiene precios" "HTTPS/JSON + OAuth2"
        sistema.nucleo -> otras "Lee JSON-LD de una ficha" "HTTPS"

        // ---------------------------------------------------------------- C3 (nucleo)
        sistema.ui -> sistema.nucleo.operaciones "Agregar, actualizar, verificar"
        sistema.ui -> sistema.nucleo.comparador "Comparar una referencia"
        sistema.ui -> sistema.nucleo.motor "Calcular y exportar el presupuesto"
        sistema.ui -> sistema.nucleo.registro "Buscar en proveedores"
        sistema.cli -> sistema.nucleo.operaciones "Agregar, actualizar, verificar"
        sistema.cli -> sistema.nucleo.comparador "match"
        sistema.cli -> sistema.nucleo.registro "search"
        sistema.nucleo.operaciones -> sistema.nucleo.registro "Pide un listado por codigo o link"
        sistema.nucleo.operaciones -> sistema.nucleo.repositorio "Guarda listados y precios"
        sistema.nucleo.comparador -> sistema.nucleo.registro "Busca la referencia en cada proveedor"
        sistema.nucleo.motor -> sistema.nucleo.repositorio "Lee y guarda presupuestos"
        sistema.nucleo.registro -> sistema.fuentes "Lee plataforma e IVA de cada tienda" "Archivo"
        sistema.nucleo.registro -> sistema.nucleo.adaptadores "Delega segun plataforma"
        sistema.nucleo.registro -> sistema.nucleo.adaptadorSonepar "Delega si la tienda es Sonepar"
        sistema.nucleo.adaptadores -> sistema.nucleo.http "Hace cada consulta"
        sistema.nucleo.adaptadorSonepar -> sistema.nucleo.http "Hace cada consulta"
        sistema.nucleo.adaptadorSonepar -> sistema.sesion "Lee y renueva el token" "Archivo"
        sistema.nucleo.repositorio -> sistema.db "SQL" "sqlite3"
        sistema.nucleo.http -> dartel "Consulta" "HTTPS/JSON"
        sistema.nucleo.http -> rhona "Consulta" "HTTPS/HTML"
        sistema.nucleo.http -> magento "Consulta" "HTTPS/GraphQL"
        sistema.nucleo.http -> tecnored "Consulta" "HTTPS/JSON"
        sistema.nucleo.http -> sonepar "Consulta con token" "HTTPS/JSON + OAuth2"
        sistema.nucleo.http -> otras "Consulta" "HTTPS"

        // ---------------------------------------------------------------- respuestas (para vistas dinamicas)
        dartel -> sistema.nucleo "Devuelve productos y precios" "HTTPS/JSON" "Respuesta"
        rhona -> sistema.nucleo "Devuelve HTML con codigo y precio" "HTTPS/HTML" "Respuesta"
        sonepar -> sistema.nucleo "Devuelve productos, precios o 401" "HTTPS/JSON" "Respuesta"
        tecnored -> sistema.nucleo "Devuelve 429 cuando recibe muchas consultas" "HTTPS" "Respuesta"
        sistema.nucleo -> sistema.ui "Devuelve resultados o un error comprensible" "Llamada en proceso" "Respuesta"
        sistema.nucleo -> sistema.cli "Devuelve resultados y errores por sitio" "Llamada en proceso" "Respuesta"
        sistema.ui -> presupuestador "Muestra resultados y entrega el Excel" "Navegador" "Respuesta"
        sistema.cli -> agente "Imprime un documento JSON" "Terminal" "Respuesta"
        sistema.sesion -> sistema.nucleo "Entrega el token guardado" "Archivo" "Respuesta"
        sistema.db -> sistema.nucleo "Devuelve listados y presupuestos" "sqlite3" "Respuesta"
        sonepar -> sistema.ingreso "Deja la sesion en el almacenamiento del navegador" "Navegador real" "Respuesta"

        // ---------------------------------------------------------------- despliegue
        local = deploymentEnvironment "Equipo_del_usuario" {
            deploymentNode "PC con Windows" "Unico equipo donde corre todo. Se instala con instalar.bat y se abre con iniciar.bat." "Windows 10/11" {
                tags "ZonaLocal"
                deploymentNode "Python 3.13 (.venv)" "Entorno virtual creado por instalar.bat." "CPython" {
                    containerInstance sistema.ui
                    containerInstance sistema.cli
                    containerInstance sistema.nucleo
                }
                deploymentNode "Chromium de Playwright" "Solo para el ingreso manual a Sonepar." "Navegador" {
                    containerInstance sistema.ingreso
                }
                deploymentNode "Carpeta data/ (ignorada por git)" "Estado local del usuario; se respalda copiando la carpeta." "Sistema de archivos" {
                    tags "ZonaDatos"
                    containerInstance sistema.db
                    containerInstance sistema.sesion
                }
                deploymentNode "Carpeta del programa" "Codigo y configuracion versionados." "Sistema de archivos" {
                    containerInstance sistema.fuentes
                }
            }
            deploymentNode "Internet" "Sitios de los proveedores; fuera de nuestro control." "Red publica" {
                tags "ZonaExterna"
                softwareSystemInstance dartel
                softwareSystemInstance rhona
                softwareSystemInstance magento
                softwareSystemInstance tecnored
                softwareSystemInstance sonepar
                softwareSystemInstance otras
            }
        }
    }

    views {
        systemContext sistema "C1_Contexto" "Quien usa el comparador y de que sitios depende." {
            title "C1 - Contexto del Comparador de precios"
            include *
            exclude "relationship.tag==Respuesta"
            autoLayout lr
        }

        container sistema "C2_Contenedores" "Procesos, archivos y datos del MVP." {
            title "C2 - Contenedores del Comparador de precios"
            include *
            exclude "relationship.tag==Respuesta"
            autoLayout lr
        }

        component sistema.nucleo "C3_Nucleo" "Componentes del nucleo: donde viven las decisiones del spike." {
            title "C3 - Nucleo de comparacion"
            include *
            exclude "relationship.tag==Respuesta"
            autoLayout lr
        }

        dynamic sistema "D_VS02_Comparar" "Comparar una referencia entre proveedores y guardar el resultado." {
            title "VS02 - Comparar una referencia del fabricante"
            1: presupuestador -> sistema.ui "Escribe AM5113 en Comparar"
            2: sistema.ui -> sistema.nucleo "Busca la referencia en cada proveedor"
            3: sistema.nucleo -> dartel "Busqueda de la tienda (API)"
            4: dartel -> sistema.nucleo "Listado con Cod Proveedor = AM5113"
            5: sistema.nucleo -> rhona "Busqueda y ficha del producto"
            6: rhona -> sistema.nucleo "Codigo Fabricante: AM5113"
            7: sistema.nucleo -> sonepar "Busqueda y precios en lote"
            8: sonepar -> sistema.nucleo "Producto con PART NUMBER = AM5113"
            9: sistema.nucleo -> sistema.ui "Coincidencias del mas barato al mas caro"
            10: sistema.ui -> presupuestador "Tabla con tipo de coincidencia preseleccionada"
            11: presupuestador -> sistema.ui "Guarda como un mismo producto"
            12: sistema.ui -> sistema.nucleo "Guarda los listados con la misma etiqueta"
            13: sistema.nucleo -> sistema.db "Inserta listados e historial"
            autoLayout lr
        }

        dynamic sistema "D_VS03_Presupuesto" "Armar un presupuesto con el proveedor mas barato y descargar el Excel." {
            title "VS03 - Armar y exportar un presupuesto"
            1: presupuestador -> sistema.ui "Agrega productos guardados a una partida"
            2: sistema.ui -> sistema.nucleo "Elige el proveedor mas barato despues del descuento"
            3: sistema.nucleo -> sistema.db "Lee listados y guarda el presupuesto"
            4: sistema.db -> sistema.nucleo "Devuelve el presupuesto guardado"
            5: sistema.nucleo -> sistema.ui "Totales por partida, neto, IVA y archivo Excel"
            6: sistema.ui -> presupuestador "Muestra totales y entrega el Excel"
            autoLayout lr
        }

        dynamic sistema "D_Pausa_429" "Un proveedor limita las consultas: la herramienta se detiene y lo informa." {
            title "Fallo controlado - Tecnored responde 429"
            1: presupuestador -> sistema.ui "Actualiza precios"
            2: sistema.ui -> sistema.nucleo "Vuelve a consultar cada listado"
            3: sistema.nucleo -> tecnored "Consulta un codigo"
            4: tecnored -> sistema.nucleo "429: demasiadas consultas"
            5: sistema.nucleo -> sistema.ui "Tecnored en pausa N minutos; los demas proveedores siguen"
            6: sistema.ui -> presupuestador "Aviso con los minutos de espera, sin precio inventado"
            autoLayout lr
        }

        dynamic sistema "D_Sonepar_Sesion" "La sesion de Sonepar vencio: una persona vuelve a ingresar y la consulta sigue." {
            title "Sonepar - sesion vencida y reconexion manual"
            1: sistema.nucleo -> sistema.sesion "Lee el token guardado"
            2: sistema.nucleo -> sonepar "Renueva el token"
            3: sonepar -> sistema.nucleo "401: el token vencio"
            4: sistema.nucleo -> sistema.ui "Pide usar Conectar Sonepar"
            5: presupuestador -> sistema.ui "Pulsa Conectar Sonepar"
            6: sistema.ui -> sistema.ingreso "Abre la ventana de ingreso"
            7: sistema.ingreso -> sonepar "Pagina de login"
            8: presupuestador -> sonepar "Ingresa como invitado y resuelve el reCAPTCHA"
            9: sonepar -> sistema.ingreso "Sesion en el almacenamiento del navegador"
            10: sistema.ingreso -> sistema.sesion "Guarda token, cliente y usuario"
            autoLayout lr
        }

        dynamic sistema "D_Agente_JSON" "Un agente de IA compara precios por la linea de comandos." {
            title "Agente de IA - consulta por linea de comandos"
            1: agente -> sistema.cli "cli --json match AM5113"
            2: sistema.cli -> sistema.nucleo "Busca la referencia en cada proveedor"
            3: sistema.nucleo -> dartel "Consulta"
            4: dartel -> sistema.nucleo "Listados"
            5: sistema.nucleo -> sistema.cli "Resultados y errores por sitio"
            6: sistema.cli -> agente "JSON con precio con y sin IVA, stock y tipo de coincidencia"
            autoLayout lr
        }

        deployment sistema local "DEP_Local" "Todo corre en el PC del usuario; solo los proveedores estan fuera." {
            title "Despliegue - Equipo del usuario"
            include *
            exclude "relationship.tag==Respuesta"
            autoLayout lr
        }

        styles {
            element "Person" {
                shape person
                background #56718A
                color #FFFFFF
            }
            element "Software System" {
                shape roundedbox
                background #0C527A
                color #FFFFFF
            }
            element "SistemaEvaluado" {
                background #173B5D
                color #FFFFFF
            }
            element "Proveedor" {
                background #F1EDE7
                color #544633
                stroke #A89D8A
            }
            element "Restringido" {
                stroke #B5523B
                strokeWidth 4
            }
            element "Container" {
                shape roundedbox
                background #E3ECF5
                color #173B5D
            }
            element "Frontend" {
                shape webbrowser
                background #CDE5F7
                color #153E5B
            }
            element "Nucleo" {
                background #2B6289
                color #FFFFFF
            }
            element "BaseDatos" {
                shape cylinder
                background #E5EAF0
                color #243F56
            }
            element "Archivo" {
                shape folder
                background #ECEAF2
                color #463D64
            }
            element "Auxiliar" {
                background #E5EEE8
                color #20513D
            }
            element "Destacado" {
                stroke #2B6289
                strokeWidth 6
            }
            element "Component" {
                shape roundedbox
                background #EDF3F7
                color #173B5D
            }
            element "AplicacionC3" {
                background #D7E9DE
                color #20533E
            }
            element "IntegracionC3" {
                background #E9E2F2
                color #4A3666
            }
            element "ControlC3" {
                background #DBE4EC
                color #213F56
            }
            element "PersistenciaC3" {
                background #E9EBEE
                color #334454
            }
            element "Deployment Node" {
                background #E9EFF5
                color #213F56
                stroke #8FA5B7
            }
            element "ZonaLocal" {
                background #F0F3F6
                color #243F56
            }
            element "ZonaDatos" {
                background #ECEAF2
                color #463D64
            }
            element "ZonaExterna" {
                background #F7F3EE
                color #544633
            }
            relationship "Relationship" {
                color #60758A
                thickness 2
            }
        }
    }
}
