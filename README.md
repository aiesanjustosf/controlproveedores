# AIE | Control integral de proveedores – ARCA
Versión 2.1 — uso interno.

## Actualización de v1
Reemplazar los archivos del repositorio existente por el contenido de este ZIP, incluyendo `economico.py`. Mantener los logos institucionales originales si ya fueron personalizados. No es necesario crear otro repositorio. Streamlit detectará el nuevo commit. Para una instalación nueva, crear un repositorio privado, subir todo (incluidos `.streamlit/config.toml` y `.python-version`), seleccionar `app.py` y Python 3.12 en Advanced settings. Local: `pip install -r requirements.txt` y `streamlit run app.py`.

## Uso
1. Cargar el Excel ARCA Recibidos_salida y uno o más mayores de proveedores; asociar cada mayor con su CUIT.
2. Seleccionar período y cargar los mayores del mismo período y empresa. El movimiento económico se filtra por fecha de emisión ARCA y fecha contable del mayor. El control de saldos corresponde al archivo completo.
3. Opcionalmente cargar auxiliares y confirmar sus funciones sugeridas: bonificaciones, NC pendientes, NC netas / a rendir u otra cuenta.
4. Revisar la clasificación de movimientos no fiscales. Se puede modificar en el editor; las métricas y el Excel se recalculan. Las correcciones no persisten fuera de la sesión.
5. Elegir proveedor o conjunto en el tablero. El Excel exporta todos los proveedores controlados y conserva trazabilidad por asiento y fila.

## Criterio económico
Efecto sobre deuda = Haber − Debe del mayor del proveedor. Facturas positivas y NC negativas en ARCA. Diferencia fiscal = total fiscal del mayor (incluye todas sus líneas fiscales, aun si no están conciliadas por numeración) − ARCA. Diferencia económica = total mayor excluyendo pagos ordinarios − ARCA. La composición incluye diferencia fiscal, bonificaciones, otros internos, cancelaciones NC, ajustes anteriores, otros ajustes y movimientos sin clasificar. Un signo positivo implica mayor incremento de deuda o menor reducción. No equivale necesariamente a un error o a deuda exigible.

- El motor sugiere clasificaciones por tipo, texto y función auxiliar. Recibos PRPG sin descripción, con referencia RCP y efecto negativo, se sugieren como pagos ordinarios; revisar y corregir si corresponde. Los desconocidos se incluyen en la diferencia y se informan por valor absoluto para evitar compensaciones invisibles.
- Los auxiliares NO se suman a la deuda: únicamente permiten identificar contrapartidas por coincidencia de asiento, fecha y referencia con una línea única del mayor de proveedor. Las líneas sin vínculo se muestran aparte. No se determina la aplicación de NC fiscales a bonificaciones individuales ni la composición histórica de saldos.
- Las NC netas se comparan únicamente con una línea vinculada en una cuenta con función NC netas / a rendir; se invierte el signo auxiliar (contrapartida). Si no hay una única línea, queda pendiente. No sustituye al control de IVA Compras. Las coincidencias probables se mantienen señaladas.
- El control fiscal conserva clave CUIT/tipo/letra/punto de venta/número, tolerancia $1, coincidencias probables por fecha e importe y detección de ambiguos. Los duplicados se muestran sin asumir que son errores (pueden ser asientos partidos). Diferencia fiscal absoluta = suma de absolutos por fila de detalle fiscal, incluidos faltantes y sobrantes; no es necesariamente el ajuste contable a realizar.
- Control de saldos: inicial + Debe − Haber. El alcance es el Excel recibido, no una consulta en vivo a ARCA. Las fechas fuera del período quedan excluidas del análisis económico; revisar períodos anteriores para comprobantes desplazados. Los proveedores sin mayor se muestran aparte.
- Moneda extranjera: se conserva hipótesis v1 de total original multiplicado por tipo de cambio; no validada. Otros formatos de exportación requieren pruebas. El mayor del proveedor no permite identificar inequívocamente empresa/sucursal por fila.
- Excel conserva números reales; separadores visuales dependen de configuración regional. El tablero presenta formato argentino. No se incluyen datos reales del cliente en este repositorio. Usar acceso restringido para datos sensibles.

## Validación del caso real (octubre 2026)
- ARCA: 45 comprobantes; 31 exactos, 13 dentro de $1, 1 posible numeración.
- Diferencia fiscal neta $0,03; absoluta $0,93.
- Bonificaciones −$70.798.627,05; otros internos −$150.951,09; cancelaciones +$134.633.266,32; ajustes anteriores +$33.736.423,00.
- Movimiento contable sin pagos $429.594.467,87; diferencia económica +$97.420.111,21. Pagos excluidos −$457.399.712,76. Control de cierre $0,00.
- 36 NC vinculadas al auxiliar de netos; diferencia neta $0,15.
- Pruebas del motor y exportación con los cinco archivos reales. No se verificó el despliegue en Streamlit Cloud. Logos provisionales heredados de v1.

## Cambios 2.1
- Los mayores auxiliares pueden omitir `Compr.Rel.`; se aceptan cuentas sin movimientos que solo contienen saldo anterior. El mayor del proveedor conserva el requisito de referencia para la conciliación fiscal.
- Se reconocen variantes de encabezados de mayor. Los errores de lectura identifican el archivo y las columnas faltantes.
- Los auxiliares con movimientos sin referencia no se vinculan automáticamente. Los auxiliares inválidos se omiten con una advertencia de análisis parcial y quedan documentados en Excel (Incidencias de carga).
- Validado el motor con los archivos de octubre y noviembre de 2026. En octubre se conserva la diferencia económica de $97.420.111,21; en noviembre (mayor hasta el 26/11), la diferencia económica es -$48.053.033,55. Los dos auxiliares sin movimientos conservan sus saldos y cierran a cero de diferencia.
- No se modifican los criterios de signos, clasificación económica ni tolerancia. No se verifica la aplicación histórica de NC a bonificaciones.
