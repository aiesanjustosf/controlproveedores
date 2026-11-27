import streamlit as st
import pandas as pd
from pathlib import Path
from motor import arca, mayor, reconcile, export
from economico import (role, ROLES, detail, economic, fiscal_detail, nc_net, CATEGORIES, FIS, PAY, BON, CAN, UNK)
import hashlib

st.set_page_config(page_title='AIE | Control integral de proveedores',page_icon='assets/favicon.png',layout='wide')
if Path('assets/logo.png').exists():
    _,c,_=st.columns([4,1,4]);c.image('assets/logo.png',use_container_width=True)
st.markdown('<h1 style="text-align:center;color:#17365d">AIE | Control integral de proveedores</h1><p style="text-align:center">Conciliación económica y fiscal · ARCA · Versión 2.1</p>',unsafe_allow_html=True)

def fmt(v):return f'{v:,.2f}'.translate(str.maketrans(',.','.,'))
def money(v):return '$ '+fmt(v)
def show(df):
    if df.empty: st.info('Sin registros para mostrar.');return
    view=df.copy()
    for c in view:
        if any(x in c for x in ['Total','Diferencia','Saldo','Debe','Haber','Neto','IVA','Ex/Ng','Otros','Bonificaciones','Cancelaciones','Ajustes','Pagos','Movimientos sin clasificar']) and pd.api.types.is_numeric_dtype(view[c]):view[c]=view[c].map(lambda v:fmt(v) if pd.notna(v) else '')
    st.dataframe(view,hide_index=True,use_container_width=True)
def select_period(df,col,period):return df if period=='Todos' else df[df[col].str.startswith(period)].copy()
def sumcols(frame,cols):return {c:round(float(frame[c].sum()),2) for c in cols}

try:
    empresa=st.text_input('Empresa / cliente')
    fa=st.file_uploader('Comprobantes recibidos de ARCA',type=['xlsx','xls'])
    fm=st.file_uploader('Mayores de proveedores (uno por proveedor)',type=['xlsx','xls'],accept_multiple_files=True)
    fx=st.file_uploader('Mayores auxiliares (opcional)',type=['xlsx','xls'],accept_multiple_files=True)
    tol=st.number_input('Tolerancia fiscal de importe ($)',min_value=0.0,value=1.0,step=0.05)
    if not fa or not fm: st.info('Cargá el archivo ARCA y al menos un mayor de proveedor.');st.stop()
    full=arca(fa); names=full.groupby('CUIT')['Proveedor'].first().to_dict();opts=list(names)
    period=st.selectbox('Período del control',['Todos']+sorted(full['Fecha ARCA'].str[:7].unique().tolist()),index=1 if full['Fecha ARCA'].str[:7].nunique()==1 else 0)
    a=select_period(full,'Fecha ARCA',period)
    st.caption('El resumen económico compara fechas de emisión ARCA y fechas contables dentro del período seleccionado. Los saldos de archivo incluyen todos sus movimientos. Usá mayores de la misma empresa y período.')
    mappings=[]; balances=[]; originals=[]; rs=[];es=[];aux=[];auxbalances=[]
    for i,f in enumerate(fm):
        m,title,b=mayor(f)
        selected=st.selectbox(f'{title} — {f.name}',opts,index=0 if len(opts)==1 else None,format_func=lambda x:f'{x} | {names[x]}',key=f'map{i}')
        mappings.append((selected,select_period(m,'Fecha mayor',period),f.name,b))
        if len(m)!=len(mappings[-1][1]):st.warning(f'{f.name}: {len(m)-len(mappings[-1][1])} movimientos fuera del período excluidos del control económico.')
    if any(x[0] is None for x in mappings):st.warning('Asigná todos los CUIT.');st.stop()
    if len({x[0] for x in mappings})!=len(mappings):st.error('Cargá un único mayor por CUIT para evitar duplicaciones.');st.stop()
    for c,m,filename,b in mappings:
        subset=a[a.CUIT==c];r,e=reconcile(subset,m,tol);r['Archivo mayor']=filename;e['CUIT']=c;e['Archivo mayor']=filename;rs.append(r);es.append(e);balances.append({'CUIT':c,'Archivo':filename,**b});originals.append(m.assign(CUIT=c,Archivo=filename))
    r=pd.concat(rs,ignore_index=True);e=pd.concat(es,ignore_index=True);orig=pd.concat(originals,ignore_index=True);bal=pd.DataFrame(balances)
    if fx:
        st.markdown('**Clasificación de cuentas auxiliares**')
        st.caption('Confirmá la función sugerida de cada cuenta. Sus movimientos sirven como respaldo y no se suman nuevamente al mayor del proveedor.')
    aux_errors=[]
    for i,f in enumerate(fx):
        try:
            x,title,b=mayor(f,auxiliary=True)
        except Exception as exc:
            aux_errors.append({'Archivo':f.name,'Incidencia':str(exc)})
            st.warning(f'Auxiliar omitido: {exc}')
            continue
        if x.empty:
            st.info(f'{f.name}: sin movimientos; se conserva el saldo anterior.')
        elif not b['Columna referencia presente']:
            st.warning(f'{f.name}: sin columna de comprobante relacionado; sus movimientos no se vincularán automáticamente.')
        fun=st.selectbox(f'{title} — {f.name}',ROLES,index=ROLES.index(role(title)),key=f'aux{i}_{f.name}')
        aux.append(select_period(x,'Fecha mayor',period).assign(Cuenta=title,Archivo=f.name,Función=fun));auxbalances.append({'Archivo':f.name,'Función':fun,**b})
    if aux_errors:st.warning('ANÁLISIS AUXILIAR PARCIAL: uno o más archivos no pudieron procesarse. Revisá las incidencias antes de interpretar el respaldo de ajustes.')
    auxraw=pd.concat(aux,ignore_index=True) if aux else pd.DataFrame();auxbal=pd.DataFrame(auxbalances)
    keys=['Asiento','Fecha mayor','Referencia']
    # Only unique provider rows receive auxiliary links. Auxiliary rows may be split; preserve all.
    valid=orig[~orig.duplicated(keys,keep=False) & orig.Referencia.ne('')]
    linked=auxraw.merge(valid[keys+['CUIT','Total mayor','Archivo','Fila mayor']],on=keys,how='inner',suffixes=(' auxiliar',' proveedor')) if not auxraw.empty else pd.DataFrame()
    unlinked=auxraw.merge(valid[keys],on=keys,how='left',indicator=True).query('_merge == "left_only"').drop(columns='_merge') if not auxraw.empty else pd.DataFrame()
    d=detail(orig,auxraw)
    edits=d[d['Clasificación']!=FIS].copy()
    if len(edits):
        with st.expander('Revisar / modificar clasificación de movimientos no fiscales',expanded=False):
            st.caption('Los recibos PRPG sin descripción y con efecto deudor se sugieren como pagos ordinarios. Revisá los ajustes y modificá la clasificación si corresponde; el resumen se recalcula. Los no clasificados se incluyen en la diferencia económica.')
            cols=['CUIT','Asiento','Fecha mayor','Referencia','Concepto','Total mayor','Cuentas auxiliares','Clasificación']
            edit=edits[cols].copy();edit['Total mayor']=edit['Total mayor'].map(fmt)
            sig=hashlib.sha256((period+str([(c,f) for c,_,f,_ in mappings])+str(edit.to_dict())+str([(f.name,len(f.getvalue())) for f in fx])).encode()).hexdigest()[:16]
            edited=st.data_editor(edit,hide_index=True,use_container_width=True,disabled=[c for c in cols if c!='Clasificación'],column_config={'Clasificación':st.column_config.SelectboxColumn('Clasificación',options=CATEGORIES,required=True)},key='clas_'+sig)
            d.loc[edited.index,'Clasificación']=edited['Clasificación'].where(edited['Clasificación'].isin(CATEGORIES),edits['Clasificación'])
    eco=[];bridges=[];fiscalrows=[];netrows=[]
    for c,_,_,_ in mappings:
        rr=r[r.CUIT==c];dd=d[d.CUIT==c];ss,bb=economic(a[a.CUIT==c],dd)
        ff=fiscal_detail(rr,dd).assign(CUIT=c,Proveedor=names[c]);fiscalrows.append(ff)
        ss['Total diferencia fiscal absoluta']=round(float(ff.Diferencia.abs().sum()),2)
        ss.update({'Total facturas y ND ARCA':round(float(rr.loc[rr.Tipo.isin(['F','D']),'Total ARCA'].sum()),2),'Total facturas y ND mayor':round(float(dd.loc[(dd.Clasificación==FIS)&dd.Tipo.isin(['F','D']),'Total mayor'].sum()),2),'Total NC ARCA':round(float(-rr.loc[rr.Tipo=='C','Total ARCA'].sum()),2),'Total NC mayor':round(float(-dd.loc[(dd.Clasificación==FIS)&(dd.Tipo=='C'),'Total mayor'].sum()),2)});eco.append({'CUIT':c,'Proveedor':names[c],**ss});bridges.append(bb.assign(CUIT=c,Proveedor=names[c]))
        if not linked.empty:
            nn=nc_net(rr,linked[linked.CUIT==c].rename(columns={'Total mayor auxiliar':'Total mayor'}))
            if not nn.empty:netrows.append(nn.assign(CUIT=c,Proveedor=names[c]))
    eco=pd.DataFrame(eco);bridge=pd.concat(bridges,ignore_index=True);fd=pd.concat(fiscalrows,ignore_index=True);net=pd.concat(netrows,ignore_index=True) if netrows else pd.DataFrame()
    scope=st.selectbox('Proveedor del tablero',['Todos']+[x[0] for x in mappings],format_func=lambda x:'Todos los proveedores controlados' if x=='Todos' else f'{x} | {names[x]}',index=1 if len(mappings)==1 else 0)
    def scoped(df):return df if scope=='Todos' or 'CUIT' not in df else df[df.CUIT==scope]
    current=scoped(eco);s=sumcols(current,[c for c in eco.columns if c not in ['CUIT','Proveedor']]);dr=scoped(d);fr=scoped(fd);rr=scoped(r)
    st.subheader('Resumen económico integral')
    c1,c2,c3=st.columns(3);c1.metric('Movimiento fiscal neto ARCA',money(s['Total ARCA neto']));c2.metric('Movimiento contable sin pagos',money(s['Total contable sin pagos']));c3.metric('DIFERENCIA ECONÓMICA',money(s['Diferencia económica']),delta=None)
    st.caption('Signo positivo: mayor incremento de deuda (o menor reducción) registrado por el cliente respecto de ARCA. Negativo: menor incremento. No implica automáticamente un error contable.')
    c1,c2,c3=st.columns(3);c1.metric('Fiscal registrado',money(s['Total fiscal registrado']));c2.metric('Diferencia fiscal neta',money(s['Diferencia fiscal']));c3.metric('Diferencia fiscal absoluta',money(s['Total diferencia fiscal absoluta']))
    c1,c2,c3=st.columns(3);c1.metric('Bonificaciones internas (efecto deuda)',money(s[BON]));c2.metric('Cancelaciones NC fiscales',money(s[CAN]));c3.metric('Pagos ordinarios excluidos',money(s[PAY]))
    if s['Total sin clasificar absoluto']!=0:st.warning('Movimientos sin clasificar incluidos en la diferencia: '+money(s['Total sin clasificar absoluto'])+' (importe absoluto). Revisá el detalle.')
    if s['Diferencia de control']!=0:st.error('La composición no cierra contra el mayor. Revisá la clasificación.')
    comp=scoped(bridge).groupby('Componente',sort=False,as_index=False)['Diferencia aportada'].sum();comp['Diferencia aportada']=comp['Diferencia aportada'].round(2);comp['Diferencia acumulada']=comp['Diferencia aportada'].cumsum().round(2)
    st.markdown('**Composición de la diferencia económica**');show(comp)
    if comp['Diferencia aportada'].abs().sum():st.bar_chart(comp.set_index('Componente')['Diferencia aportada'])
    st.caption('Control: movimiento total del mayor = movimiento sin pagos + pagos ordinarios. Diferencia de control: '+money(s['Diferencia de control']))
    if not auxbal.empty:
        st.markdown('**Saldos de cuentas auxiliares cargadas (archivo completo)**');show(auxbal[['Cuenta','Función','Saldo inicial','Debe','Haber','Saldo informado','Diferencia saldo','Movimientos']]);st.caption('Los saldos históricos no representan necesariamente créditos pendientes de recibir. No se determina respaldo individual de bonificaciones en esta versión.')
    st.subheader('Control fiscal de comprobantes')
    f1,f2,f3,f4=st.columns(4)
    f1.metric('Facturas / ND ARCA',money(rr.loc[rr.Tipo.isin(['F','D']),'Total ARCA'].sum()));f2.metric('Facturas / ND mayor',money(dr.loc[(dr.Clasificación==FIS)&dr.Tipo.isin(['F','D']),'Total mayor'].sum()));f3.metric('NC ARCA',money(-rr.loc[rr.Tipo=='C','Total ARCA'].sum()));f4.metric('NC mayor',money(-dr.loc[(dr.Clasificación==FIS)&(dr.Tipo=='C'),'Total mayor'].sum()))
    ok=rr.Estado.isin(['Exacto','Dentro de tolerancia']);missing=rr.Estado.eq('Faltante');potential=rr.Estado.eq('Posible error de numeración')
    for col,label,v in zip(st.columns(5),['ARCA','Conciliados','Faltantes','Posible numeración','Otros a revisar'],[len(rr),int(ok.sum()),int(missing.sum()),int(potential.sum()),int((~ok & ~missing & ~potential).sum())]):col.metric(label,v)
    summary=r.groupby(['CUIT','Proveedor','Estado'],dropna=False).agg(Comprobantes=('Estado','size'),Total_ARCA=('Total ARCA','sum')).reset_index().rename(columns={'Total_ARCA':'Total ARCA'})
    allok=r.Estado.isin(['Exacto','Dentro de tolerancia']);allmissing=r.Estado.eq('Faltante')
    sheets={'Resumen económico':eco,'Composición diferencia':bridge,'Detalle económico':d,'Detalle diferencia fiscal':fd,'Bonificaciones':d[d.Clasificación==BON],'Cancelaciones NC':d[d.Clasificación==CAN],'Otros ajustes':d[d.Clasificación.isin(CATEGORIES[1:-1]) & ~d.Clasificación.eq(CAN)],'Pagos excluidos':d[d.Clasificación==PAY],'NC netas':net,'Saldos auxiliares':auxbal,'Auxiliares sin vínculo':unlinked,'Resumen':summary,'Control ARCA':r,'Faltantes':r[allmissing],'Diferencias':r[(r.Diferencia.fillna(0)!=0)|r['Fecha diferente'].astype(bool)],'Posibles coincidencias':r[r.Estado.isin(['Posible error de numeración','Coincidencia ambigua'])],'Duplicados ARCA':r[r.Estado.eq('Duplicado / ambiguo')],'No informados':e[e.Estado.eq('No informado en ARCA')],'Internos':e[e.Estado.eq('Interno')],'Otros movimientos':e,'Saldos':bal,'Imputaciones':linked,'Auxiliares originales':auxraw,'Mayor original':orig,'ARCA original':a,'ARCA sin mayor':a[~a.CUIT.isin([x[0] for x in mappings])],'Parámetros':pd.DataFrame([{'Empresa':empresa,'Periodo':period,'Tolerancia':tol,'Criterio':'Efecto deuda = Haber - Debe. Diferencia = mayor sin pagos menos ARCA. Auxiliares no se suman. Clasificaciones revisables.'}])}
    if aux_errors:sheets['Incidencias de carga']=pd.DataFrame(aux_errors)
    tabs=st.tabs(['Detalle económico','Diferencia fiscal','Bonificaciones y NC','Control ARCA','Pendientes','Movimientos contables','Saldos','Auxiliares'])
    with tabs[0]:
        show(current);classes=st.multiselect('Filtrar clasificación',CATEGORIES+[FIS],default=[c for c in CATEGORIES if c!=PAY]);show(dr[dr.Clasificación.isin(classes)]);st.caption(f'Comprobantes ARCA de proveedores sin mayor cargado: {len(sheets["ARCA sin mayor"])}')
    with tabs[1]:
        st.caption('Cada importe fiscal de ARCA y cada movimiento fiscal del mayor se contabiliza una sola vez. Las coincidencias probables se presentan como tales. La diferencia absoluta suma valores absolutos por fila, incluyendo faltantes y sobrantes.')
        show(fr[fr.Diferencia.ne(0)|~fr.Estado.eq('Exacto')]);show(scoped(summary))
    with tabs[2]:
        st.markdown('**Bonificaciones internas: respaldo específico pendiente de identificar**');show(dr[dr.Clasificación==BON]);st.markdown('**Cancelaciones de NC fiscales**');show(dr[dr.Clasificación==CAN]);st.caption('La igualdad de totales de cancelaciones y NC no demuestra la aplicación a bonificaciones específicas.')
        c1,c2=st.columns(2);c1.metric('Total NC fiscales registradas',money(-dr.loc[(dr.Clasificación==FIS)&(dr.Tipo=='C'),'Total mayor'].sum()));c2.metric('Cancelaciones menos NC registradas',money(s[CAN]+dr.loc[(dr.Clasificación==FIS)&(dr.Tipo=='C'),'Total mayor'].sum()))
        st.markdown('**NC netas / a rendir: comparación por asiento y referencia**');n=scoped(net)
        if not n.empty:
            matched=n[n['Neto auxiliar'].notna()];st.caption(f'{len(matched)} de {len(n)} notas vinculadas de forma única. Comparación neta de vinculadas: '+money(matched['Diferencia neto'].sum()))
        show(n)
    with tabs[3]:
        states=st.multiselect('Estado',sorted(rr.Estado.unique()),default=sorted(rr.Estado.unique()));show(rr[rr.Estado.isin(states)])
    with tabs[4]:show(rr[(~ok)|rr['Fecha diferente'].astype(bool)]);st.caption('Las coincidencias probables no se consideran conciliadas.')
    with tabs[5]:show(scoped(e))
    with tabs[6]:show(scoped(bal));show(auxbal)
    with tabs[7]:
        st.caption('Vínculo por asiento, fecha y referencia únicos del mayor. No sumar auxiliares al total del proveedor. Los mayores de proveedor no incluyen empresa/sucursal por fila: verificar que correspondan al mismo cliente.');show(scoped(linked));st.markdown('**Auxiliares sin vínculo único**');show(unlinked);st.markdown('**Auxiliares originales del período**');show(auxraw)
    st.download_button('Descargar informe Excel integral (todos los proveedores controlados)',export(sheets),file_name='AIE_Control_Integral_Proveedores.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',type='primary')
except Exception as exc:st.error(f'No fue posible procesar los archivos: {exc}')
finally:st.markdown('---');st.caption('Herramienta para uso interno AIE – Developers Alfonso Alderete')
