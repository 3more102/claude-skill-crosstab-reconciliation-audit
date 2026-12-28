#!/usr/bin/env python3
"""Reconcile declared crosstab claims against explicit CSV observations."""
import argparse
import csv
import io
import json
import os
import re
import stat
import sys

LIMIT = 2*1024*1024
MAX_ROWS = 50000
MAX_CATEGORIES = 128
SCALE = 10**6
MAX_UNSCALED = 10**12
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
DECIMAL = re.compile(r"(-?)(0|[1-9][0-9]{0,16})(?:\.([0-9]{1,6}))?\Z")
SEVERITY = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


class Invalid(ValueError):
    pass


def fingerprint(s):
    return s.st_dev,s.st_ino,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns


def read_regular(path):
    if os.name != "posix" or not all(hasattr(os,x) for x in ("O_NOFOLLOW","O_NONBLOCK")):
        raise Invalid("POSIX nofollow/nonblock required")
    pre=os.lstat(path)
    if not stat.S_ISREG(pre.st_mode) or pre.st_size>LIMIT:
        raise Invalid("input must be regular, nonsymlink and at most 2 MiB")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or fingerprint(pre)!=fingerprint(opened):
            raise Invalid("input identity or metadata changed before open")
        chunks=[]; count=0
        while count<=LIMIT:
            chunk=os.read(fd,min(65536,LIMIT+1-count))
            if not chunk: break
            chunks.append(chunk);count+=len(chunk)
        post=os.fstat(fd)
        if (count>LIMIT or count!=opened.st_size or fingerprint(opened)!=fingerprint(post)
                or fingerprint(opened)!=fingerprint(os.lstat(path))):
            raise Invalid("input changed or exceeds size bound")
        return b"".join(chunks).decode("utf-8")
    finally:
        os.close(fd)


def pairs(p):
    out={}
    for k,v in p:
        if k in out: raise Invalid("duplicate JSON key")
        out[k]=v
    return out


def bad_number(raw):
    raise Invalid("JSON fractional/nonfinite numbers forbidden; use decimal strings")


def bounded_int(raw):
    if len(raw)>3: raise Invalid("unsupported integer")
    return int(raw)


def fields(obj, keys, where):
    if type(obj) is not dict or set(obj)!=set(keys):
        raise Invalid(f"{where}: unexpected or missing keys")


def name(x):
    if type(x) is not str or not ID.fullmatch(x):
        raise Invalid("invalid category identifier")
    return x


def amount(x, limit=MAX_UNSCALED):
    if type(x) is not str or not (m:=DECIMAL.fullmatch(x)):
        raise Invalid("amount must be a canonical signed decimal string, at most six fractional digits")
    sign,whole,frac=m.groups()
    units=int(whole)*SCALE+int((frac or "").ljust(6,"0"))
    if units>limit*SCALE:
        raise Invalid("amount exceeds absolute bound")
    return -units if sign else units


def fmt(n):
    whole,frac=divmod(abs(n),SCALE)
    return ("-" if n<0 else "")+str(whole)+("." + f"{frac:06d}".rstrip("0") if frac else "")


def categories(xs):
    if type(xs) is not list or not 1<=len(xs)<=MAX_CATEGORIES:
        raise Invalid("category count outside 1..128")
    out=[name(x) for x in xs]
    if len(out)!=len(set(out)): raise Invalid("duplicate category")
    return out


def claim_map(xs, key_fields, allowed):
    if type(xs) is not list or len(xs)>len(allowed):
        raise Invalid("claim array exceeds category count")
    result={}
    for item in xs:
        fields(item,tuple(key_fields)+("value",),"claim")
        k=tuple(name(item[f]) for f in key_fields)
        if k not in allowed or k in result: raise Invalid("unknown or duplicate claim category")
        result[k]=None if item["value"] is None else amount(item["value"], MAX_UNSCALED*MAX_ROWS)
    return result


def observations(raw, rowset, colset):
    # Exact header order and strict row shape; repeated observations are additive.
    reader=csv.reader(io.StringIO(raw,newline=""),strict=True)
    header=next(reader,None)
    if header!=["row","column","value"]: raise Invalid("CSV header must be row,column,value")
    totals={}; count=0
    for rec in reader:
        count+=1
        if count>MAX_ROWS or len(rec)!=3: raise Invalid("CSV record count or shape invalid")
        r,c=map(name,rec[:2])
        if r not in rowset or c not in colset: raise Invalid("CSV contains undeclared category")
        totals[r,c]=totals.get((r,c),0)+amount(rec[2])
    return totals,count


def audit(manifest, raw):
    fields(manifest, ("schema_version","rows","columns","evidence","claims"),"manifest")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"]!=1:
        raise Invalid("schema_version must be integer 1")
    rows,cols=categories(manifest["rows"]),categories(manifest["columns"])
    evidence=manifest["evidence"]
    if type(evidence) is not str or evidence not in ("complete","incomplete","unknown"):
        raise Invalid("invalid evidence declaration")
    claims=manifest["claims"]
    fields(claims,("cells","row_totals","column_totals","grand_total"),"claims")
    cells={(r,c) for r in rows for c in cols}
    cm=claim_map(claims["cells"],("row","column"),cells)
    rm=claim_map(claims["row_totals"],("row",),{(r,) for r in rows})
    km=claim_map(claims["column_totals"],("column",),{(c,) for c in cols})
    gm=claims["grand_total"]
    gm=None if gm is None else amount(gm, MAX_UNSCALED*MAX_ROWS)
    totals,count=observations(raw,set(rows),set(cols))
    rt={r:sum(totals.get((r,c),0) for c in cols) for r in rows}
    ct={c:sum(totals.get((r,c),0) for r in rows) for c in cols}
    grand=sum(rt.values())
    entries=[]

    def compare(kind,key,claimed,observed):
        if claimed is None:
            status,code="REVIEW","CLAIM_ABSENT"
        elif evidence!="complete":
            status,code="REVIEW","EVIDENCE_NOT_COMPLETE"
        elif claimed!=observed:
            status,code="FAIL","MISMATCH"
        else:
            status,code="PASS","MATCH"
        entries.append(dict(kind=kind,key=list(key),status=status,code=code,
                            claimed=None if claimed is None else fmt(claimed),
                            observed_partial_or_total=fmt(observed)))

    for r in rows:
        for c in cols: compare("cell",(r,c),cm.get((r,c)),totals.get((r,c),0))
    for r in rows: compare("row_total",(r,),rm.get((r,)),rt[r])
    for c in cols: compare("column_total",(c,),km.get((c,)),ct[c])
    compare("grand_total",(),gm,grand)
    # Check internally claimed margins independent of observations whenever
    # all component claims exist, including incomplete evidence.
    findings=[]
    def reconcile(kind,key,parts,target):
        if target is not None and all(p is not None for p in parts):
            computed=sum(parts)
            if computed!=target:
                findings.append(dict(kind=kind,key=list(key),status="FAIL",
                    code="CLAIM_ARITHMETIC_MISMATCH",claimed=fmt(target),sum_of_claims=fmt(computed)))
    for r in rows: reconcile("row_total",(r,),[cm.get((r,c)) for c in cols],rm.get((r,)))
    for c in cols: reconcile("column_total",(c,),[cm.get((r,c)) for r in rows],km.get((c,)))
    reconcile("grand_from_rows",(),[rm.get((r,)) for r in rows],gm)
    reconcile("grand_from_columns",(),[km.get((c,)) for c in cols],gm)
    reconcile("grand_from_cells",(),[cm.get((r,c)) for r in rows for c in cols],gm)
    row_claims=[rm.get((r,)) for r in rows]
    col_claims=[km.get((c,)) for c in cols]
    if all(x is not None for x in row_claims) and all(x is not None for x in col_claims):
        if sum(row_claims)!=sum(col_claims):
            findings.append(dict(kind="row_column_totals",key=[],status="FAIL",
                code="CLAIM_ARITHMETIC_MISMATCH",claimed=fmt(sum(row_claims)),
                sum_of_claims=fmt(sum(col_claims))))

    status=max((e["status"] for e in entries+findings),key=SEVERITY.get)
    return dict(status=status,evidence=evidence,observation_count=count,entries=entries,
                findings=findings,observed_grand_total=fmt(grand))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest");p.add_argument("observations")
    a=p.parse_args()
    try:
        data=json.loads(read_regular(a.manifest),object_pairs_hook=pairs,
                        parse_constant=bad_number,parse_float=bad_number,parse_int=bounded_int)
        result=audit(data,read_regular(a.observations))
    except OSError:
        result={"status":"FAIL","findings":[{"code":"INVALID_INPUT","message":"Cannot read admitted input file"}]}
    except (ValueError,RecursionError,csv.Error) as exc:
        result={"status":"FAIL","findings":[{"code":"INVALID_INPUT","message":str(exc)}]}
    print(json.dumps(result,indent=2,ensure_ascii=True))
    return SEVERITY[result["status"]]


if __name__=="__main__":
    sys.exit(main())
