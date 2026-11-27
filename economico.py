"""Economic bridge. Provider ledger is the only source of accounting effects."""
import pandas as pd
import re
from motor import norm

BON='Bonificaciones internas'
INT='Otros comprobantes internos'
CAN='Cancelaciones de NC fiscales'
ANT='Ajustes de períodos anteriores'
AJU='Otros ajustes identificados'
UNK='Movimientos sin clasificar'
PAY='Pagos ordinarios'
FIS='Comprobantes fiscales'
CATEGORIES=[BON,INT,CAN,ANT,AJU,UNK,PAY]
ROLES=['Bonificaciones','NC pendientes','NC netas / a rendir','Otra cuenta']

def role(title):
    t=norm(title)
    if 'pendiente' in t and ('nc' in t or 'credito' in t):return ROLES[1]
    if 'a rendir' in t or 'a reindir' in t or 'a reind' in t:return ROLES[2]
    if 'bonific' in t:return ROLES[0]
    return ROLES[3]

def classify(r,roles):
    t=norm(r['Concepto']); ref=norm(r['Referencia']); cl=norm(r['Clase'])
    if r['Tipo'] and r['Letra']!='I':return FIS
    if r['Letra']=='I':return BON if 'bonific' in t or ROLES[0] in roles else INT
    if ('cancela' in t or 'reversion' in t or 'reversa' in t) and (re.search(r'\bnc\b',t) or 'nota' in t and 'credito' in t):return CAN
    if 'ajuste' in t and ('anterior' in t or re.search(r'\b\d{1,2}[/.-]\d{4}\b',t)):
        matches=re.findall(r'\b(\d{1,2})[/.-](\d{4})\b',t)
        if 'anterior' in t or any(f'{y}-{int(m):02}'<r['Fecha mayor'][:7] for m,y in matches):return ANT
    if 'ajuste' in t or 'reclasif' in t:return AJU
    # Blank receipt with debit effect is a conventional payment in the tested format.
    # Positive or described receipts are never silently excluded.
    if cl=='prpg' and r['Total mayor']<0 and ROLES[1] not in roles and (not t and ref.startswith('rcp ') or re.match(r'^(pago|transferencia|orden de pago)\b',t)):return PAY
    return UNK

def detail(m,aux):
    x=m.copy()
    lookup={}
    if not aux.empty:
        for _,r in aux.iterrows():
            if not r['Referencia']:continue
            k=(r['Asiento'],r['Fecha mayor'],r['Referencia']);lookup.setdefault(k,[]).append(r)
    # Match also reference to avoid unrelated entries with same journal number.
    keys=['Asiento','Fecha mayor','Referencia']
    counts=x.groupby(keys,dropna=False)['Asiento'].transform('size')
    roles=[]; accounts=[]; classes=[]
    for i,(_,r) in enumerate(x.iterrows()):
        hits=lookup.get(tuple(r[k] for k in keys),[]) if counts.iloc[i]==1 else []
        rr=sorted({h['Función'] for h in hits});cc=sorted({h['Cuenta'] for h in hits})
        roles.append(' | '.join(rr));accounts.append(' | '.join(cc));classes.append(classify(r,rr))
    x['Cuentas auxiliares']=accounts;x['Funciones auxiliares']=roles;x['Clasificación']=classes;x['Clasificación automática']=classes
    x['Total efecto deuda']=x['Total mayor']
    return x

def economic(a,x):
    sums=x.groupby('Clasificación')['Total mayor'].sum().to_dict()
    get=lambda k:round(float(sums.get(k,0)),2)
    fiscal=round(float(a['Total ARCA'].sum()),2);cont=get(FIS);diff=round(cont-fiscal,2)
    adjusted=round(sum(get(k) for k in [FIS]+[k for k in CATEGORIES if k!=PAY]),2)
    delta=round(adjusted-fiscal,2);pay=get(PAY);ledger=round(float(x['Total mayor'].sum()),2)
    residual=round(ledger-adjusted-pay,2)
    gross_unknown=round(float(x.loc[x['Clasificación']==UNK,'Total mayor'].abs().sum()),2)
    summary={'Total ARCA neto':fiscal,'Total fiscal registrado':cont,'Diferencia fiscal':diff,**{k:get(k) for k in CATEGORIES},'Total contable sin pagos':adjusted,'Diferencia económica':delta,'Total movimientos mayor':ledger,'Diferencia de control':residual,'Total sin clasificar absoluto':gross_unknown}
    rows=[('Diferencia fiscal',diff)]+[(k,get(k)) for k in CATEGORIES if k!=PAY]
    bridge=pd.DataFrame(rows,columns=['Componente','Diferencia aportada']);bridge['Diferencia acumulada']=bridge['Diferencia aportada'].cumsum().round(2)
    return summary,bridge

def fiscal_detail(r,x):
    # Matched and probable rows are counted once; every unmatched ledger row is retained.
    rows=[]; used=set()
    for _,v in r.iterrows():
        matched=pd.notna(v['Fila mayor']) and pd.notna(v['Total mayor'])
        if matched:used.add(int(v['Fila mayor']))
        actual=float(v['Total mayor']) if matched else 0.0
        rows.append({'Estado':v['Estado'],'Fecha ARCA':v['Fecha ARCA'],'Fecha mayor':v['Fecha mayor'],'Referencia ARCA':f"{v['Tipo']} {v['Letra']} {v['PV']}-{v['Número']}",'Referencia mayor':v['Referencia mayor'],'Asiento':v['Asiento'],'Total ARCA':v['Total ARCA'],'Total mayor':actual,'Diferencia':round(actual-v['Total ARCA'],2),'Fila ARCA':v['Fila ARCA'],'Fila mayor':v['Fila mayor']})
    for _,v in x[x['Clasificación']==FIS].iterrows():
        if int(v['Fila mayor']) in used:continue
        rows.append({'Estado':'Fiscal sin vínculo confirmado','Fecha mayor':v['Fecha mayor'],'Referencia mayor':v['Referencia'],'Asiento':v['Asiento'],'Total ARCA':0.0,'Total mayor':v['Total mayor'],'Diferencia':v['Total mayor'],'Fila mayor':v['Fila mayor']})
    return pd.DataFrame(rows,columns=['Estado','Fecha ARCA','Fecha mayor','Referencia ARCA','Referencia mayor','Asiento','Total ARCA','Total mayor','Diferencia','Fila ARCA','Fila mayor'])

def nc_net(r,aux):
    rows=[]
    if aux.empty:return pd.DataFrame()
    z=aux[aux['Función']==ROLES[2]]
    if z.empty:return pd.DataFrame()
    for _,v in r[r.Tipo=='C'].iterrows():
        hits=z[(z.Asiento==v.Asiento)&(z['Fecha mayor']==v['Fecha mayor'])&(z.Referencia==v['Referencia mayor'])] if v.Asiento else z.iloc[0:0]
        # ARCA signed net, auxiliary credit is opposite to provider debit.
        expected=-abs(float(v['Neto ARCA']));actual=-float(hits['Total mayor'].sum()) if len(hits)==1 else None
        rows.append({'Estado':'Sin vínculo único' if actual is None else 'Identificado (numeración a revisar)' if v.Estado=='Posible error de numeración' else 'Identificado','Asiento':v.Asiento,'Referencia mayor':v['Referencia mayor'],'Neto ARCA':expected,'Neto auxiliar':actual,'Diferencia neto':round(actual-expected,2) if actual is not None else None})
    return pd.DataFrame(rows)
