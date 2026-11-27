import pandas as pd
import re, unicodedata, io
from collections import Counter

def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(x).lower()) if not unicodedata.combining(c)).strip()
def txt(x): return '' if pd.isna(x) else str(x).strip()
def number(x):
    if pd.isna(x) or x=='': return 0.0
    if isinstance(x,str): x=x.replace('$','').strip(); x=x.replace('.','').replace(',','.') if ',' in x else x
    return round(float(x),2)
def integer(x): return str(int(float(x)))
def date(x):
    d=pd.to_datetime(x,dayfirst=True,errors='coerce'); return '' if pd.isna(d) else d.strftime('%Y-%m-%d')
def read(source,kind,auxiliary=False):
    filename=getattr(source,'name',str(source))
    try:
        raw=pd.read_excel(source,header=None,dtype=object)
    except Exception as exc:
        raise ValueError(f'{filename}: no se pudo leer el Excel: {exc}') from exc
    required={'fecha emision','nro. doc. emisor','total'} if kind=='arca' else {'asiento','fecha','concepto','debe','haber','saldo'} | (set() if auxiliary else {'compr.rel.'})
    aliases={'compr rel':'compr.rel.','compr.rel':'compr.rel.','comp. rel.':'compr.rel.','comprobante relacionado':'compr.rel.','comp':'comp.','comprobante':'comp.','nro asiento':'asiento','nro. asiento':'asiento','fecha contable':'fecha','descripcion':'concepto'} if kind=='mayor' else {}
    best=set()
    for i,row in raw.iterrows():
        heads=[aliases.get(norm(x),norm(x)) for x in row]
        if len(required.intersection(heads))>len(required.intersection(best)):best=set(heads)
        if required.issubset(heads):
            df=raw.iloc[i+1:].copy(); df.columns=heads; df=df.dropna(how='all'); df['fila excel']=df.index+1
            title=next((txt(v) for v in raw.iloc[:i,0] if norm(v).startswith('mayor de cta')),txt(raw.iloc[0,0]))
            return df,title
    raise ValueError(f'{filename}: no se encontraron encabezados compatibles ({kind}). Columnas faltantes: {", ".join(sorted(required-best))}.')
def arca(source):
    df,_=read(source,'arca'); out=[]
    for _,r in df.iterrows():
        if not txt(r['nro. doc. emisor']): continue
        t=norm(r.get('tipo','')); concept=norm(r.get('concepto',''))
        t={'f':'F','c':'C','d':'D'}.get(t, 'C' if 'credito' in concept else 'D' if 'debito' in concept else 'F' if 'factura' in concept else '?')
        pv,n=integer(r['punto de venta']),integer(r['numero desde']); end=integer(r.get('numero hasta',n))
        currency=txt(r.get('moneda','$')); total=number(r['total']); rate=number(r.get('tipo cambio',1))
        amount=round(abs(total)*rate,2) if currency not in ('$','PES','ARS') and rate>0 else abs(total)
        amount=-amount if t=='C' else amount
        out.append({'CUIT':integer(r['nro. doc. emisor']),'Proveedor':txt(r.get('denominacion emisor')),'Tipo':t,'Letra':txt(r['letra']).upper(),'PV':pv,'Número':n,'Hasta':end,'Fecha ARCA':date(r['fecha emision']),'Moneda':currency,'Cambio':rate,'Total original':total,'Total ARCA':amount,'Neto ARCA':number(r.get('neto',0)),'IVA ARCA':number(r.get('iva',0)),'Ex/Ng ARCA':number(r.get('ex/ng',0)),'Otros ARCA':number(r.get('otros conceptos',0)),'Fila ARCA':r['fila excel']})
    return pd.DataFrame(out)
def mayor(source,auxiliary=False):
    df,title=read(source,'mayor',auxiliary=auxiliary); out=[]; opening=None; closing=None
    for _,r in df.iterrows():
        if 'saldo anterior' in norm(r.get('concepto')):
            opening=number(r['saldo']); continue
        if not txt(r['asiento']) or not date(r.get('fecha')): continue
        ref=txt(r.get('compr.rel.')); match=re.fullmatch(r'([FCD])\s*([A-Z])\s*[- ]\s*(\d+)\s*[- ]\s*(\d+)',ref.upper()); t,l,pv,n=match.groups() if match else ('','','0','0')
        d,h=number(r['debe']),number(r['haber']); closing=number(r['saldo'])
        out.append({'Asiento':integer(r['asiento']),'Fecha mayor':date(r['fecha']),'Clase':txt(r.get('comp.')),'Referencia':ref,'Concepto':txt(r.get('concepto')),'Debe':d,'Haber':h,'Saldo':closing,'Total mayor':round(h-d,2),'Tipo':t,'Letra':l,'PV':str(int(pv)),'Número':str(int(n)),'Fila mayor':r['fila excel'],'Usuario':txt(r.get('usuario')),'Cuenta asociada':txt(r.get('cuenta asociada')),'Empresa origen':txt(r.get('empresa')),'Sucursal':txt(r.get('sucursal')),'Observación':txt(r.get('observacion'))})
    if closing is None: closing=opening
    calc=round(opening+sum(x['Debe']-x['Haber'] for x in out),2) if opening is not None else None
    return pd.DataFrame(out,columns=['Asiento','Fecha mayor','Clase','Referencia','Concepto','Debe','Haber','Saldo','Total mayor','Tipo','Letra','PV','Número','Fila mayor','Usuario','Cuenta asociada','Empresa origen','Sucursal','Observación']),title,{'Cuenta':title,'Saldo inicial':opening,'Debe':sum(x['Debe'] for x in out),'Haber':sum(x['Haber'] for x in out),'Saldo calculado':calc,'Saldo informado':closing,'Diferencia saldo':round(calc-closing,2) if calc is not None and closing is not None else None,'Movimientos':len(out),'Columna referencia presente':'compr.rel.' in df.columns}
def key(r):return tuple(r[x] for x in ['Tipo','Letra','PV','Número'])
def reconcile(a,m,tol=1):
    aa=a.to_dict('records'); mm=m.to_dict('records'); fiscal=[i for i,r in enumerate(mm) if r['Tipo'] and r['Letra']!='I']; ak=Counter(key(r) for r in aa); mk=Counter(key(mm[i]) for i in fiscal); used=set(); results=[]; pending=[]
    def record(r,i,status):
        z=mm[i] if i is not None else {}; diff=round(z['Total mayor']-r['Total ARCA'],2) if z else None
        results.append({**r,'Estado':status,'Referencia mayor':z.get('Referencia',''),'Asiento':z.get('Asiento',''),'Fecha mayor':z.get('Fecha mayor',''),'Total mayor':z.get('Total mayor'),'Diferencia':diff,'Fecha diferente':bool(z and r['Fecha ARCA']!=z['Fecha mayor']),'Fila mayor':z.get('Fila mayor'),'Concepto mayor':z.get('Concepto','')})
    for r in aa:
        k=key(r); hits=[i for i in fiscal if key(mm[i])==k]
        if r['Tipo']=='?' or r['Número']!=r['Hasta'] or (r['Moneda'] not in ('$','ARS','PES') and r['Cambio']<=0): record(r,None,'Formato fiscal a revisar'); continue
        if ak[k]>1 or len(hits)>1: record(r,None,'Duplicado / ambiguo');continue
        if not hits: pending.append(r);continue
        i=hits[0];used.add(i);d=round(mm[i]['Total mayor']-r['Total ARCA'],2);record(r,i,'Exacto' if d==0 else 'Dentro de tolerancia' if abs(d)<=tol else 'Diferencia de importe')
    candidates={j:[i for i in fiscal if i not in used and mk[key(mm[i])]==1 and ak[key(mm[i])]==0 and key(mm[i])[:3]==key(r)[:3] and mm[i]['Fecha mayor']==r['Fecha ARCA'] and abs(round(mm[i]['Total mayor']-r['Total ARCA'],2))<=tol] for j,r in enumerate(pending)}
    counts=Counter(i for ids in candidates.values() for i in ids)
    for j,r in enumerate(pending):
        ids=candidates[j]
        if len(ids)==1 and counts[ids[0]]==1: used.add(ids[0]);record(r,ids[0],'Posible error de numeración')
        else: record(r,None,'Coincidencia ambigua' if ids else 'Faltante')
    extra=[]
    for i,r in enumerate(mm):
        if i in used:continue
        status='Interno' if r['Letra']=='I' else ('Duplicado / ambiguo' if mk[key(r)]>1 or ak[key(r)]>1 else 'No informado en ARCA') if i in fiscal else 'Pago / ajuste' if r['Clase']=='PRPG' else 'Movimiento a revisar'
        extra.append({**r,'Estado':status})
    return pd.DataFrame(results,columns=list(a.columns)+['Estado','Referencia mayor','Asiento','Fecha mayor','Total mayor','Diferencia','Fecha diferente','Fila mayor','Concepto mayor']),pd.DataFrame(extra,columns=list(m.columns)+['Estado'])
def export(sheets):
    buf=io.BytesIO()
    with pd.ExcelWriter(buf,engine='xlsxwriter',engine_kwargs={'options':{'strings_to_formulas':False,'strings_to_urls':False}}) as w:
        money=w.book.add_format({'num_format':'#,##0.00;[Red](#,##0.00)'}); header=w.book.add_format({'bold':True,'bg_color':'#17365D','font_color':'white','text_wrap':True}); warn=w.book.add_format({'bg_color':'#FCE4D6'})
        for name,df in sheets.items():
            df.to_excel(w,sheet_name=name[:31],index=False); ws=w.sheets[name[:31]];ws.freeze_panes(1,0)
            if len(df.columns):
                ws.autofilter(0,0,len(df),len(df.columns)-1);ws.set_row(0,30)
                for j,c in enumerate(df.columns):
                    ws.write(0,j,c,header);width=min(65,max(15,len(c)+2,int(df[c].astype(str).str.len().max() or 0)+2)) if len(df) else max(15,len(c)+2);ws.set_column(j,j,width,money if any(x in c for x in ['Total','Diferencia','Saldo','Debe','Haber','Neto','IVA','Ex/Ng','Otros','Bonificaciones','Cancelaciones','Ajustes','Pagos','Movimientos sin clasificar']) and pd.api.types.is_numeric_dtype(df[c]) else None)
                if 'Estado' in df and len(df): 
                    j=df.columns.get_loc('Estado');ws.conditional_format(1,j,len(df),j,{'type':'text','criteria':'containing','value':'Faltante','format':warn})
    return buf.getvalue()
