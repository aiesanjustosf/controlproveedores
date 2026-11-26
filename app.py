import streamlit as st
import pandas as pd
from motor import arca, mayor, reconcile, export
from pathlib import Path
st.set_page_config(page_title='AIE | Control de Proveedores',page_icon='assets/favicon.png',layout='wide')
st.markdown('<h1 style="text-align:center;color:#17365d">AIE | Control de Proveedores</h1><p style="text-align:center">Conciliación de comprobantes ARCA y registros contables</p>',unsafe_allow_html=True)
if Path('assets/logo.png').exists():
    _,c,_=st.columns([2,1,2]);c.image('assets/logo.png',use_container_width=True)
def fmt(v):return f'{v:,.2f}'.translate(str.maketrans(',.','.,'))
def show(df):
    if df.empty: st.info('Sin registros para mostrar.');return
    view=df.copy()
    for c in view:
        if any(x in c for x in ['Total','Diferencia','Saldo','Debe','Haber','Neto','IVA','Ex/Ng','Otros']) and pd.api.types.is_numeric_dtype(view[c]):view[c]=view[c].map(lambda v:fmt(v) if pd.notna(v) else '')
    st.dataframe(view,hide_index=True,use_container_width=True)
try:
    empresa=st.text_input('Empresa / cliente')
    fa=st.file_uploader('Comprobantes recibidos de ARCA',type=['xlsx','xls'])
    fm=st.file_uploader('Mayores de proveedores (uno por proveedor)',type=['xlsx','xls'],accept_multiple_files=True)
    fx=st.file_uploader('Mayores auxiliares (opcional)',type=['xlsx','xls'],accept_multiple_files=True)
    tol=st.number_input('Tolerancia de importe ($)',min_value=0.0,value=1.0,step=0.05)
    if not fa or not fm: st.info('Cargá el archivo ARCA y al menos un mayor de proveedor.');st.stop()
    a=arca(fa); names=a.groupby('CUIT')['Proveedor'].first().to_dict(); opts=list(names)
    period=st.selectbox('Período de emisión ARCA',['Todos']+sorted(a['Fecha ARCA'].str[:7].unique().tolist()))
    if period!='Todos':a=a[a['Fecha ARCA'].str.startswith(period)]
    if a.empty: st.warning('No hay comprobantes en el período.');st.stop()
    st.caption('Seleccioná el CUIT de cada mayor. Los movimientos del mayor se comparan íntegramente; cargá el período correspondiente.')
    mappings=[]; balances=[]; originals=[]
    for i,f in enumerate(fm):
        m,title,b=mayor(f); selected=st.selectbox(f'{title} — {f.name}',opts,index=0 if len(opts)==1 else None,format_func=lambda x:f'{x} | {names[x]}',key=f'map{i}');mappings.append((selected,m,f.name,b))
    if any(x[0] is None for x in mappings):st.warning('Asigná todos los CUIT.');st.stop()
    if len({x[0] for x in mappings})!=len(mappings):st.error('Cargá un único mayor por CUIT para evitar duplicaciones.');st.stop()
    rs=[]; es=[]; links=[]; aux=[]
    for c,m,filename,b in mappings:
        subset=a[a.CUIT==c];r,e=reconcile(subset,m,tol);r['Archivo mayor']=filename;e['CUIT']=c;e['Archivo mayor']=filename;rs.append(r);es.append(e);balances.append({'CUIT':c,**b});originals.append(m.assign(CUIT=c,Archivo=filename))
    r=pd.concat(rs,ignore_index=True);e=pd.concat(es,ignore_index=True);orig=pd.concat(originals,ignore_index=True); bal=pd.DataFrame(balances)
    for f in fx:
        x,title,b=mayor(f);x=x.assign(Cuenta=title,Archivo=f.name);aux.append(x)
        join=x.merge(orig[['Asiento','CUIT','Referencia','Total mayor','Archivo']],on='Asiento',how='inner',suffixes=(' auxiliar',' proveedor'));links.append(join)
    linked=pd.concat(links,ignore_index=True) if links else pd.DataFrame(); auxraw=pd.concat(aux,ignore_index=True) if aux else pd.DataFrame()
    st.subheader('Resultado del control'); ok=r.Estado.isin(['Exacto','Dentro de tolerancia']); missing=r.Estado.eq('Faltante'); potential=r.Estado.eq('Posible error de numeración')
    cols=st.columns(5)
    for col,label,v in zip(cols,['ARCA','Conciliados','Faltantes','Posible numeración','Otros a revisar'],[len(r),int(ok.sum()),int(missing.sum()),int(potential.sum()),int((~ok & ~missing & ~potential).sum())]):col.metric(label,v)
    c1,c2,c3=st.columns(3);c1.metric('Facturas / débitos ARCA','$ '+fmt(r.loc[r['Tipo'].isin(['F','D']),'Total ARCA'].sum()));c2.metric('Notas de crédito ARCA','$ '+fmt(abs(r.loc[r.Tipo=='C','Total ARCA'].sum())));c3.metric('Neto ARCA','$ '+fmt(r['Total ARCA'].sum()))
    summary=r.groupby(['CUIT','Proveedor','Estado'],dropna=False).agg(Comprobantes=('Estado','size'),Total_ARCA=('Total ARCA','sum')).reset_index().rename(columns={'Total_ARCA':'Total ARCA'})
    sheets={'Resumen':summary,'Control ARCA':r,'Faltantes':r[missing],'Diferencias':r[(r.Diferencia.fillna(0)!=0)|r['Fecha diferente'].astype(bool)],'Posibles coincidencias':r[r.Estado.isin(['Posible error de numeración','Coincidencia ambigua'])],'Duplicados ARCA':r[r.Estado.eq('Duplicado / ambiguo')],'No informados':e[e.Estado.eq('No informado en ARCA')],'Internos':e[e.Estado.eq('Interno')],'Otros movimientos':e,'Saldos':bal,'Imputaciones':linked,'Auxiliares originales':auxraw,'Mayor original':orig,'ARCA original':a,'ARCA sin mayor':a[~a.CUIT.isin([x[0] for x in mappings])],'Parámetros':pd.DataFrame([{'Empresa':empresa,'Periodo':period,'Tolerancia':tol,'Criterio':'Total mayor = Haber - Debe; auxiliares no suman al total'}])}
    tab=st.tabs(['Resumen','Control ARCA','Pendientes','Movimientos contables','Saldos','Auxiliares'])
    with tab[0]:show(summary);st.caption(f'Comprobantes ARCA de proveedores sin mayor cargado: {len(sheets["ARCA sin mayor"])}')
    with tab[1]:
        states=st.multiselect('Estado',sorted(r.Estado.unique()),default=sorted(r.Estado.unique()));show(r[r.Estado.isin(states)])
    with tab[2]:show(r[(~ok)|r['Fecha diferente'].astype(bool)]);st.caption('Las coincidencias probables no se consideran conciliadas.')
    with tab[3]:show(e)
    with tab[4]:show(bal)
    with tab[5]:st.caption('Cruce por asiento: verificar empresa/sucursal cuando el número no sea único. No se suman importes auxiliares al total fiscal.');show(linked);show(auxraw)
    st.download_button('Descargar informe Excel',export(sheets),file_name='AIE_Control_Proveedores.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',type='primary')
except Exception as exc:st.error(f'No fue posible procesar los archivos: {exc}')
finally:st.markdown('---');st.caption('Herramienta para uso interno AIE – Developers Alfonso Alderete')
