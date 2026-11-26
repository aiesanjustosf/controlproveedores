# AIE | Control de Proveedores – ARCA
Versión 1.0 — uso interno.

## Publicación
1. Descomprimir el ZIP y subir **su contenido** a la raíz de un repositorio privado de GitHub, incluyendo `.streamlit/config.toml`.
2. En Streamlit Community Cloud crear una app, elegir repositorio, rama y `app.py`. En Advanced settings seleccionar Python 3.12.
3. Para ejecución local: `pip install -r requirements.txt` y `streamlit run app.py`.
4. Sustituir `assets/logo.png` y `assets/favicon.png` por los originales institucionales. Se incluyen identificadores gráficos provisionales.

## Uso
Cargar exportación de ARCA (formato Recibidos_salida) y un mayor por proveedor (formato Mayor por subcuenta). Asociar explícitamente cada mayor con su CUIT. El control se ejecuta automáticamente. Los mayores auxiliares son opcionales. Seleccionar período de ARCA y cargar mayores del mismo período. Exportar el informe Excel.

## Criterios
- Identidad fiscal: CUIT asignado, tipo F/C/D, letra, punto de venta y número. Ceros iniciales no afectan la coincidencia.
- Comparación firmada: Haber menos Debe; NC negativas. Diferencia = mayor menos ARCA. Tolerancia predeterminada $1. Las fechas distintas se señalan incluso si coincide el importe.
- Una coincidencia probable de numeración exige candidato único por fecha, tipo, letra, punto de venta e importe dentro de tolerancia; no se confirma automáticamente.
- Claves repetidas se marcan ambiguas; no se agregan automáticamente (podrían ser líneas de alícuotas o asientos partidos).
- Internos letra I y pagos PRPG separados. Los auxiliares se relacionan por asiento y nunca se suman al comprobante fiscal; revisar colisiones entre empresas/sucursales.
- El saldo se verifica como inicial + Debe - Haber. El alcance del control es el archivo recibido, no una consulta en vivo a ARCA.
- Moneda extranjera: hipótesis de total en moneda original multiplicado por tipo de cambio; verificar formato antes de usar en producción. Rangos de numeración quedan a revisar.
- No se valida IVA contable sin Libro IVA Compras. No se han validado otros formatos de exportación.
- Los proveedores sin mayor se muestran aparte; no se califican como faltantes. No se incluyen datos del cliente en el repositorio.
- Para información sensible usar despliegue con acceso restringido. La aplicación no escribe archivos cargados en disco, aunque el alojamiento procesa los datos en memoria.
- Excel utiliza valores numéricos reales; el separador visual depende de la configuración regional de Excel.

## Validación
Con los archivos Unilever octubre 2026: 45 comprobantes, 31 exactos, 13 dentro de $1, 1 posible error de numeración (29678 vs 26978), 3 internos, 11 pagos/ajustes; diferencia de saldo $0. Motor y exportación probados; interfaz no probada en Streamlit Cloud.
