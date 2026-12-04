# Comparador de precios — guía de uso

Herramienta local que busca el mismo producto en varios proveedores eléctricos (Dartel, Rhona, Vitel,
Tecnored, Sonepar, Estec y otros) y los ordena del más barato al más caro. Lo comparado se guarda, se
actualiza con un botón y sirve para armar presupuestos que se descargan en Excel. Todo queda en este
computador.

## Instalar (una sola vez)

1. Instala Python desde <https://www.python.org/downloads/> marcando **Add python.exe to PATH**.
2. Abre `instalar.bat` (doble clic). Tarda unos minutos y termina con "Listo".

## Abrir

Doble clic en `iniciar.bat`. Se abre una pestaña del navegador con la herramienta. Para cerrarla,
cierra la ventana negra que quedó abierta.

## Las pestañas

| Pestaña | Para qué sirve |
| --- | --- |
| **Comparar** | Escribes la referencia del fabricante (por ejemplo `AM5113`) y muestra ese producto en cada proveedor, del más barato al más caro. Lo guardado queda agrupado como un mismo producto. |
| **Productos** | Lo que tienes guardado, con precio con IVA y neto. **Actualizar precios** vuelve a consultar todo. Al marcar una fila se ve el historial de precios. El ✔ marca el proveedor más barato con stock de cada producto. |
| **Agregar** | Guardar un producto por el código del proveedor (varios a la vez), por el link de su página, o a mano cuando el proveedor no publica precios. |
| **Buscar** | Buscar por nombre o código en los proveedores y guardar los resultados que marques. |
| **Presupuesto** | Armar el presupuesto: partidas, materiales, descuentos por proveedor, tolerancia, mano de obra y gastos generales. **Descargar Excel** entrega el resumen, una hoja por partida y la lista de compras. |
| **Fuentes** | La lista de proveedores, si su precio incluye IVA, **Verificar sitios**, **Conectar Sonepar** y agregar una tienda nueva. |

## Cosas que conviene saber

- **Referencia del fabricante:** escríbela como la imprime el fabricante (`124 02`, no `12402`).
- **Coincidencias en Comparar:** "misma referencia" es el mismo producto. "Referencia en el nombre"
  hay que revisarla: puede ser un pack u otro color.
- **Precios e IVA:** la herramienta guarda el precio como lo muestra cada tienda y calcula el resto.
  Sonepar muestra precios sin IVA; los demás, con IVA. Se puede cambiar en **Fuentes**.
- **En el presupuesto** el precio de cada material es el del proveedor con IVA; el presupuesto calcula
  el neto y aplica el descuento del proveedor (negativo si es recargo).
- **Sonepar** necesita una sesión. En **Fuentes → Conectar Sonepar** se abre una ventana: entra como
  invitado y resuelve el reCAPTCHA; la ventana se cierra sola. Si pasa mucho tiempo sin uso, hay que
  repetirlo.
- **"Pidió una pausa":** el sitio recibió muchas consultas seguidas (pasa sobre todo con Tecnored).
  Espera los minutos que indica el mensaje; no hace falta reiniciar.
- **Un proveedor dejó de funcionar:** usa **Fuentes → Verificar sitios**. Si aparece ❌, el sitio
  cambió y hay que avisar a quien mantiene la herramienta.
- **Agregar una tienda nueva:** en **Fuentes** escribe su dirección. Si es de un tipo conocido queda
  con buscador; si no, sus productos se agregan por link o a mano.

## Dónde quedan los datos

En la carpeta `data/` junto a este programa: `presupuestos.db` (productos, historial y presupuestos)
y la sesión de Sonepar. Para respaldar, copia esa carpeta. No se sube a ningún servidor.
